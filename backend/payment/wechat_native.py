"""
微信 Native Pay 适配器 (V2 API)

使用微信支付 V2 接口：
- 统一下单: https://api.mch.weixin.qq.com/pay/unifiedorder
- 签名方式: MD5
- 交易类型: NATIVE (扫码支付)

config 字段:
  - mch_id: 商户号
  - api_v2_key: API V2 密钥
  - app_id: 微信 AppID (可选，NATIVE 可不传)
  - notify_url: 回调地址 (由 _fill_notify_url 自动填充)
"""

import hashlib
import xml.etree.ElementTree as ET

import httpx

from payment.base import PaymentAdapter, CreateOrderResult, NotifyResult

UNIFIED_ORDER_URL = "https://api.mch.weixin.qq.com/pay/unifiedorder"


def _make_sign(params: dict, key: str) -> str:
    """微信 V2 MD5 签名: 参数字典序排列 → key=value& → 追加 key → MD5 → 大写"""
    filtered = {k: v for k, v in params.items() if v is not None and v != ""}
    sorted_items = sorted(filtered.items())
    query = "&".join(f"{k}={v}" for k, v in sorted_items)
    query += f"&key={key}"
    return hashlib.md5(query.encode("utf-8")).hexdigest().upper()


def _dict_to_xml(d: dict) -> str:
    """将字典转为微信 XML 格式"""
    parts = ["<xml>"]
    for k, v in d.items():
        if v is None:
            continue
        # 字符值用 CDATA 包裹
        parts.append(f"<{k}><![CDATA[{v}]]></{k}>")
    parts.append("</xml>")
    return "".join(parts)


def _xml_to_dict(xml_str: str) -> dict:
    """解析微信 XML 响应为字典"""
    root = ET.fromstring(xml_str)
    return {child.tag: child.text or "" for child in root}


class WechatNativeAdapter(PaymentAdapter):

    def create_order(self, config: dict, order_no: str, amount: float,
                     description: str, notify_url: str,
                     client_ip: str) -> CreateOrderResult:
        mch_id = config.get("mch_id", "")
        api_key = config.get("api_v2_key", "")
        app_id = config.get("app_id", "wxpay")

        if not mch_id or not api_key:
            raise ValueError("微信支付配置不完整: 缺少 mch_id 或 api_v2_key")

        # 金额: 元 → 分
        total_fee = int(amount * 100)

        # 构造请求参数 (不含 sign)
        params = {
            "appid": app_id,
            "mch_id": mch_id,
            "nonce_str": _nonce_str(),
            "body": description[:128],  # 微信限制 128 字节
            "out_trade_no": order_no,
            "total_fee": str(total_fee),
            "spbill_create_ip": client_ip,
            "notify_url": notify_url,
            "trade_type": "NATIVE",
        }
        params["sign"] = _make_sign(params, api_key)

        # 发起请求
        xml_body = _dict_to_xml(params)
        resp = httpx.post(UNIFIED_ORDER_URL, content=xml_body.encode("utf-8"),
                          headers={"Content-Type": "application/xml"},
                          timeout=10.0)
        resp.raise_for_status()

        result = _xml_to_dict(resp.text)

        # 检查返回状态
        return_code = result.get("return_code", "")
        result_code = result.get("result_code", "")
        if return_code != "SUCCESS":
            err_msg = result.get("return_msg", "通信失败")
            raise RuntimeError(f"微信统一下单失败: {err_msg}")
        if result_code != "SUCCESS":
            err_code = result.get("err_code", "")
            err_des = result.get("err_code_des", "下单失败")
            raise RuntimeError(f"微信统一下单失败: [{err_code}] {err_des}")

        code_url = result.get("code_url", "")
        if not code_url:
            raise RuntimeError("微信统一下单成功但未返回 code_url")

        return CreateOrderResult(code_url=code_url)

    def verify_notify(self, config: dict, body: bytes) -> NotifyResult:
        api_key = config.get("api_v2_key", "")
        if not api_key:
            return NotifyResult(success=False)

        try:
            data = _xml_to_dict(body.decode("utf-8"))
        except Exception:
            return NotifyResult(success=False)

        # 提取并移除 sign
        received_sign = data.pop("sign", "")
        if not received_sign:
            return NotifyResult(success=False)

        # 用剩余参数重新计算签名
        calc_sign = _make_sign(data, api_key)
        if calc_sign != received_sign:
            return NotifyResult(success=False)

        # 检查业务结果
        if data.get("result_code") != "SUCCESS":
            return NotifyResult(success=False)

        return NotifyResult(
            success=True,
            order_no=data.get("out_trade_no", ""),
            transaction_id=data.get("transaction_id", ""),
        )

    def build_success_response(self):
        return "<xml><return_code><![CDATA[SUCCESS]]></return_code></xml>"

    def build_fail_response(self, message: str = ""):
        return (
            f"<xml><return_code><![CDATA[FAIL]]></return_code>"
            f"<return_msg><![CDATA[{message}]]></return_msg></xml>"
        )


def _nonce_str(length: int = 32) -> str:
    """生成随机字符串 (微信要求)"""
    import random
    import string
    return "".join(random.choices(string.ascii_letters + string.digits, k=length))
