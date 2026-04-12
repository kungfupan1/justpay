"""
微信 Native Pay 适配器 (V3 直连商户版)

完全重写以支持微信支付 V3 接口：
- 统一下单: POST /v3/pay/transactions/native
- 订单查询: GET /v3/pay/transactions/out-trade-no/{out_trade_no}
- 订单关闭: POST /v3/pay/transactions/out-trade-no/{out_trade_no}/close
- 签名方式: RSA-SHA256
- 回调解密: AEAD_AES_256_GCM
"""

import json
import time
import uuid
import base64
from urllib.parse import urlparse
from decimal import Decimal

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from payment.base import PaymentAdapter, CreateOrderResult, NotifyResult, OrderStatus, RefundResult

# 模块级全局连接池，复用 TCP 连接以提高网络性能
_http_client = httpx.Client(timeout=10.0, base_url="https://api.mch.weixin.qq.com")


# ==========================================
# 核心安全模块：签名与解密
# ==========================================

def _build_authorization(method: str, url: str, body: str,
                         mchid: str, serial_no: str, private_key_pem: str) -> str:
    """构造 V3 接口要求的 Authorization 头"""
    timestamp = str(int(time.time()))
    nonce_str = uuid.uuid4().hex

    # 解析 URL，GET 请求必须包含 Query String 才能通过验签
    parsed_url = urlparse(url)
    url_path = parsed_url.path
    if parsed_url.query:
        url_path += f"?{parsed_url.query}"

    # 构造签名串
    sign_str = f"{method}\n{url_path}\n{timestamp}\n{nonce_str}\n{body}\n"

    try:
        # 加载商户私钥
        private_key = serialization.load_pem_private_key(
            private_key_pem.encode("utf-8"), password=None
        )
        # RSA-SHA256 签名
        signature = private_key.sign(
            sign_str.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256()
        )
        signature_b64 = base64.b64encode(signature).decode("utf-8")
    except Exception as e:
        raise RuntimeError(f"微信支付生成签名失败: {str(e)}")

    return (
        f'WECHATPAY2-SHA256-RSA2048 '
        f'mchid="{mchid}",nonce_str="{nonce_str}",'
        f'timestamp="{timestamp}",serial_no="{serial_no}",'
        f'signature="{signature_b64}"'
    )

def _verify_signature(timestamp: str, nonce: str, body: str,
                      signature_b64: str, public_key_pem: str) -> bool:
    """验证微信回调头中的签名，并防重放攻击"""
    # 1. 防重放攻击校验：时间差超 5 分钟直接拒绝
    if abs(int(time.time()) - int(timestamp)) > 300:
        return False

    # 2. 构造验签串
    sign_str = f"{timestamp}\n{nonce}\n{body}\n"

    try:
        public_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        signature_bytes = base64.b64decode(signature_b64)
        public_key.verify(
            signature_bytes,
            sign_str.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256()
        )
        return True
    except Exception:
        return False

def _decrypt_resource(ciphertext_b64: str, nonce: str, associated_data: str, api_v3_key: str) -> str:
    """AEAD_AES_256_GCM 解密回调核心数据"""
    try:
        key = api_v3_key.encode("utf-8")
        nonce_bytes = nonce.encode("utf-8")
        aad = associated_data.encode("utf-8")
        ciphertext = base64.b64decode(ciphertext_b64)

        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce_bytes, ciphertext, aad)
        return plaintext.decode("utf-8")
    except Exception as e:
        raise RuntimeError(f"微信回调解密失败: {str(e)}")

def _request(method: str, url: str, config: dict, body_dict: dict = None) -> httpx.Response:
    """统一 V3 请求发送函数"""
    mchid = config.get("mchid", "")
    serial_no = config.get("mch_serial_no", "")
    private_key = config.get("mch_private_key", "")

    if not all([mchid, serial_no, private_key]):
        raise ValueError("微信支付 V3 配置不完整：缺少商户号、证书序列号或私钥")

    body_str = ""
    if body_dict is not None:
        body_str = json.dumps(body_dict, separators=(',', ':'))

    # 生成认证头
    auth_header = _build_authorization(method, url, body_str, mchid, serial_no, private_key)

    headers = {
        "Authorization": auth_header,
        "Accept": "application/json",
        "Content-Type": "application/json"
    }

    if method.upper() == "GET":
        return _http_client.get(url, headers=headers)
    else:
        return _http_client.request(method, url, content=body_str, headers=headers)


# ==========================================
# 业务适配器核心
# ==========================================

class WechatNativeAdapter(PaymentAdapter):

    def create_order(self, config: dict, order_no: str, amount: float,
                     description: str, notify_url: str, client_ip: str) -> CreateOrderResult:
        appid = config.get("appid", "")
        mchid = config.get("mchid", "")

        # 修复精度问题，使用 Decimal 进行元到分的计算
        total_fee = int(Decimal(str(amount)) * 100)

        payload = {
            "appid": appid,
            "mchid": mchid,
            "description": description[:127],
            "out_trade_no": order_no,
            "notify_url": notify_url,
            "amount": {
                "total": total_fee,
                "currency": "CNY"
            }
        }

        url = "/v3/pay/transactions/native"
        resp = _request("POST", url, config, payload)

        if resp.status_code != 200:
            err_msg = f"HTTP {resp.status_code} - {resp.text}"
            try:
                err_json = resp.json()
                err_msg = err_json.get("message", err_msg)
            except Exception:
                pass
            raise RuntimeError(f"微信 V3 下单失败: {err_msg}")

        result = resp.json()
        code_url = result.get("code_url", "")
        if not code_url:
            raise RuntimeError("微信下单成功但未返回 code_url")

        return CreateOrderResult(code_url=code_url)

    def verify_notify(self, config: dict, body: bytes, headers: dict = None) -> NotifyResult:
        if not headers:
            return NotifyResult(success=False, error_code="PARAM_ERROR", error_msg="缺失 HTTP Headers")

        wechat_pub_key = config.get("wechatpay_public_key", "")
        api_v3_key = config.get("api_v3_key", "")

        if not wechat_pub_key or not api_v3_key:
            return NotifyResult(success=False, error_code="SYSTEM_ERROR", error_msg="服务器未配置公钥或 APIv3 密钥")

        body_str = body.decode("utf-8")
        timestamp = headers.get("Wechatpay-Timestamp", "")
        nonce = headers.get("Wechatpay-Nonce", "")
        signature = headers.get("Wechatpay-Signature", "")

        # 1. 验签 + 防重放
        if not _verify_signature(timestamp, nonce, body_str, signature, wechat_pub_key):
            return NotifyResult(success=False, error_code="SIGN_ERROR", error_msg="签名验证失败或已过期")

        # 2. 解析 body
        try:
            data = json.loads(body_str)
            resource = data.get("resource", {})
            ciphertext = resource.get("ciphertext", "")
            res_nonce = resource.get("nonce", "")
            associated_data = resource.get("associated_data", "")
        except Exception:
            return NotifyResult(success=False, error_code="PARAM_ERROR", error_msg="回调 JSON 解析失败")

        # 3. 解密数据
        try:
            plaintext = _decrypt_resource(ciphertext, res_nonce, associated_data, api_v3_key)
            order_data = json.loads(plaintext)
        except Exception:
            return NotifyResult(success=False, error_code="SYSTEM_ERROR", error_msg="回调密文解密失败")

        # 4. 提取结果
        trade_state = order_data.get("trade_state")
        if trade_state != "SUCCESS":
            return NotifyResult(success=False, error_code="PARAM_ERROR", error_msg=f"订单状态非成功: {trade_state}")

        return NotifyResult(
            success=True,
            order_no=order_data.get("out_trade_no", ""),
            transaction_id=order_data.get("transaction_id", "")
        )

    def close_order(self, config: dict, order_no: str):
        mchid = config.get("mchid", "")
        url = f"/v3/pay/transactions/out-trade-no/{order_no}/close"
        payload = {"mchid": mchid}

        resp = _request("POST", url, config, payload)
        if resp.status_code not in (200, 204):
            # 记录异常但不需要向客户端抛出致命错误
            print(f"关闭微信订单 {order_no} 异常: HTTP {resp.status_code} - {resp.text}")

    def query_order(self, config: dict, order_no: str) -> OrderStatus:
        mchid = config.get("mchid", "")
        # GET 请求，URL 中带上了 Query 参数
        url = f"/v3/pay/transactions/out-trade-no/{order_no}?mchid={mchid}"

        resp = _request("GET", url, config)
        if resp.status_code != 200:
            raise RuntimeError(f"主动查询微信订单失败: HTTP {resp.status_code} - {resp.text}")

        data = resp.json()
        return OrderStatus(
            trade_state=data.get("trade_state", "UNKNOWN"),
            transaction_id=data.get("transaction_id", ""),
            success_time=data.get("success_time", "")
        )

    def refund(self, config: dict, out_refund_no: str, out_trade_no: str,
               total: int, refund: int, reason: str = "",
               notify_url: str = "") -> RefundResult:
        """
        微信 V3 申请退款 — 直连商户（普通商户）模式
        POST /v3/refund/domestic/refunds
        total/refund 单位均为「分」
        """
        payload = {
            "out_trade_no": out_trade_no,
            "out_refund_no": out_refund_no,
            "amount": {
                "refund": refund,
                "total": total,
                "currency": "CNY"
            }
        }
        if reason:
            payload["reason"] = reason
        if notify_url:
            payload["notify_url"] = notify_url

        url = "/v3/refund/domestic/refunds"
        resp = _request("POST", url, config, payload)

        if resp.status_code != 200:
            err_msg = f"HTTP {resp.status_code}"
            try:
                err_json = resp.json()
                err_msg = err_json.get("message", err_msg)
            except Exception:
                err_msg = f"{err_msg} - {resp.text}"
            return RefundResult(success=False, error_msg=f"微信退款申请失败: {err_msg}")

        data = resp.json()
        return RefundResult(
            success=True,
            refund_id=data.get("refund_id", ""),
            out_refund_no=data.get("out_refund_no", out_refund_no),
            status=data.get("status", "PROCESSING")
        )

    def query_refund(self, config: dict, out_refund_no: str) -> RefundResult:
        """
        微信 V3 查询退款状态
        GET /v3/refund/domestic/refunds/{out_refund_no}
        """
        url = f"/v3/refund/domestic/refunds/{out_refund_no}"
        resp = _request("GET", url, config)

        if resp.status_code != 200:
            err_msg = f"HTTP {resp.status_code}"
            try:
                err_json = resp.json()
                err_msg = err_json.get("message", err_msg)
            except Exception:
                err_msg = f"{err_msg} - {resp.text}"
            return RefundResult(success=False, error_msg=f"查询退款状态失败: {err_msg}")

        data = resp.json()
        # 提取实际退款金额（分）
        amount_info = data.get("amount", {})
        refund_fen = amount_info.get("refund", 0)

        return RefundResult(
            success=True,
            refund_id=data.get("refund_id", ""),
            out_refund_no=data.get("out_refund_no", out_refund_no),
            status=data.get("status", "UNKNOWN"),
            refund_amount=refund_fen,
        )

    def verify_refund_notify(self, config: dict, body: bytes, headers: dict = None) -> RefundResult:
        """
        验证退款回调通知签名并解密
        退款回调格式与支付回调相同（AES-256-GCM），但解密后字段不同：
        - out_refund_no: 商户退款单号
        - refund_status: 退款状态 (SUCCESS / CHANGE / REFUNDCLOSE)
        """
        if not headers:
            return RefundResult(success=False, error_msg="缺失 HTTP Headers")

        wechat_pub_key = config.get("wechatpay_public_key", "")
        api_v3_key = config.get("api_v3_key", "")

        if not wechat_pub_key or not api_v3_key:
            return RefundResult(success=False, error_msg="服务器未配置公钥或 APIv3 密钥")

        body_str = body.decode("utf-8")
        timestamp = headers.get("Wechatpay-Timestamp", "")
        nonce = headers.get("Wechatpay-Nonce", "")
        signature = headers.get("Wechatpay-Signature", "")

        # 1. 验签 + 防重放
        if not _verify_signature(timestamp, nonce, body_str, signature, wechat_pub_key):
            return RefundResult(success=False, error_msg="退款回调签名验证失败或已过期")

        # 2. 解析 body
        try:
            data = json.loads(body_str)
            resource = data.get("resource", {})
            ciphertext = resource.get("ciphertext", "")
            res_nonce = resource.get("nonce", "")
            associated_data = resource.get("associated_data", "")
        except Exception:
            return RefundResult(success=False, error_msg="退款回调 JSON 解析失败")

        # 3. 解密
        try:
            plaintext = _decrypt_resource(ciphertext, res_nonce, associated_data, api_v3_key)
            refund_data = json.loads(plaintext)
        except Exception:
            return RefundResult(success=False, error_msg="退款回调密文解密失败")

        # 4. 提取退款结果
        refund_status = refund_data.get("refund_status", "")
        if refund_status != "SUCCESS":
            return RefundResult(success=False, error_msg=f"退款状态非成功: {refund_status}")

        return RefundResult(
            success=True,
            refund_id=refund_data.get("refund_id", ""),
            out_refund_no=refund_data.get("out_refund_no", ""),
            status=refund_status
        )

    def build_success_response(self):
        # V3 使用外部路由层直接返回 Response(status_code=200)，此处返回 None 占位
        return None

    def build_fail_response(self, message: str = ""):
        # V3 使用外部路由层直接返回自定义 HTTP Status 和 JSON
        return {"code": "FAIL", "message": message}