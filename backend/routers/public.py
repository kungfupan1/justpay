"""
公开 API 路由（面向客户端）
"""

import os
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from database import get_db
from crypto.license_signer import LicenseSigner
from crypto.license_verifier import LicenseVerifier
from crypto.machine_code import parse_machine_code

router = APIRouter()


# ─── 获取方案 (未修改) ───
@router.get("/api/plans")
def list_plans(app_code: str = Query(..., min_length=1)):
    with get_db() as conn:
        app = conn.execute(
            "SELECT id FROM apps WHERE app_code=? AND is_active=1", (app_code,)
        ).fetchone()
        if not app:
            return {"success": False, "error": "应用不存在"}

        plans = conn.execute(
            """SELECT id, plan_code, plan_name, price, duration_days, sort_order
               FROM license_plans WHERE app_id=? AND is_active=1 ORDER BY sort_order""",
            (app["id"],),
        ).fetchall()

        key_row = conn.execute(
            "SELECT config_value FROM system_config WHERE config_key='license_public_key'"
        ).fetchone()

    return {
        "success": True,
        "data": {
            "plans": [dict(p) for p in plans],
            "public_key": key_row["config_value"] if key_row else "",
        },
    }


# ─── 创建订单 (未修改) ───
class OrderCreateReq(BaseModel):
    app_code: str
    plan_id: int
    machine_code: str


@router.post("/api/order/create")
def create_order(req: OrderCreateReq, request: Request):
    with get_db() as conn:
        # 查应用（含渠道类型）
        app = conn.execute(
            """SELECT a.id, a.payment_channel_id,
                      pc.channel_code, pc.channel_type, pc.config AS channel_config
               FROM apps a LEFT JOIN payment_channels pc ON a.payment_channel_id=pc.id
               WHERE a.app_code=? AND a.is_active=1""",
            (req.app_code,),
        ).fetchone()
        if not app:
            return {"success": False, "error": "应用不存在"}

        # 查方案
        plan = conn.execute(
            "SELECT id, plan_name, price, duration_days FROM license_plans WHERE id=? AND is_active=1",
            (req.plan_id,),
        ).fetchone()
        if not plan:
            return {"success": False, "error": "方案不存在"}

        cpu_id = parse_machine_code(req.machine_code)

        # 去重：同一机器码 + 同一方案，如已有未过期的 pending 订单则直接复用
        existing = conn.execute(
            """SELECT order_no FROM orders
               WHERE cpu_id=? AND plan_id=? AND status='pending'
                 AND created_at > datetime('now','localtime','-5 minutes')
               ORDER BY created_at DESC LIMIT 1""",
            (cpu_id, req.plan_id),
        ).fetchone()
        if existing:
            # 复用已有订单，重新调一次统一下单拿新二维码
            order_no = existing["order_no"]
        else:
            order_no = datetime.now().strftime("%Y%m%d%H%M%S") + "".join(
                str(random.randint(0, 9)) for _ in range(6)
            )
            conn.execute(
                """INSERT INTO orders (order_no, app_id, plan_id, cpu_id, amount, status, payment_channel, source)
                   VALUES (?,?,?,?,?,'pending',?,'payment')""",
                (order_no, app["id"], req.plan_id, cpu_id, plan["price"], app["channel_code"] or ""),
            )
            conn.commit()

    # 通过 adapter 调用第三方统一下单
    import json as _json
    from payment import get_adapter

    channel_config = _json.loads(app["channel_config"]) if app["channel_config"] else {}
    adapter = get_adapter(app["channel_type"])
    result = adapter.create_order(
        config=channel_config,
        order_no=order_no,
        amount=plan["price"],
        description=plan["plan_name"],
        notify_url=channel_config.get("notify_url", ""),
        client_ip=request.client.host,
    )

    return {
        "success": True,
        "data": {
            "order_no": order_no,
            "payment_channel": app["channel_code"] or "",
            "code_url": result.code_url,
            "amount": plan["price"],
        },
    }


# ─── 查询订单 (未修改) ───
@router.get("/api/order/check")
def check_order(order_no: str = Query(..., min_length=1)):
    with get_db() as conn:
        order = conn.execute(
            "SELECT * FROM orders WHERE order_no=?", (order_no,)
        ).fetchone()

    if not order:
        return {"success": False, "error": "订单不存在"}

    result = {
        "order_no": order["order_no"],
        "status": order["status"],
        "amount": order["amount"],
    }
    if order["status"] == "paid":
        result["license_code"] = order["license_code"] or ""
        result["expire_date"] = order["expire_date"] or ""

    return {"success": True, "data": result}


# ─── 验证注册码 (未修改) ───
class LicenseVerifyReq(BaseModel):
    license_code: str


@router.post("/api/license/verify")
def verify_license(req: LicenseVerifyReq):
    with get_db() as conn:
        key_row = conn.execute(
            "SELECT config_value FROM system_config WHERE config_key='license_public_key'"
        ).fetchone()

    if not key_row or not key_row["config_value"]:
        return {"success": False, "error": "系统未配置公钥"}

    result = LicenseVerifier.verify(req.license_code, key_row["config_value"])
    return {"success": True, "data": result}


# ==========================================
# 核心业务：独立抽离的发卡逻辑（支持乐观锁防并发）
# ==========================================
def _process_order_success(conn, order_no: str, transaction_id: str) -> bool:
    """
    处理订单成功状态流转及发卡（使用原生 SQL 乐观锁防高并发重复发货）
    """
    order = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
    if not order:
        return False

    if order["status"] == "paid":
        return True  # 已经被处理过了，直接返回幂等成功

    # 查方案信息与私钥
    plan = conn.execute("SELECT duration_days FROM license_plans WHERE id=?", (order["plan_id"],)).fetchone()
    key_row = conn.execute("SELECT config_value FROM system_config WHERE config_key='license_private_key'").fetchone()

    # 预生成注册码
    duration_days = plan["duration_days"]

    # 叠加已有授权：同一机器码+同一应用，取最晚到期日再叠加
    existing = conn.execute(
        "SELECT expire_date FROM licenses WHERE cpu_id=? AND app_id=? AND is_revoked=0 ORDER BY expire_date DESC LIMIT 1",
        (order["cpu_id"], order["app_id"]),
    ).fetchone()
    if existing and existing["expire_date"]:
        existing_date = datetime.strptime(existing["expire_date"], "%Y-%m-%d")
        base_date = max(existing_date, datetime.now())
    else:
        base_date = datetime.now()
    expire_date = (base_date + timedelta(days=duration_days)).strftime("%Y-%m-%d")

    # 签名用叠加后的总天数（从现在算到最终到期日）
    total_days = (base_date + timedelta(days=duration_days) - datetime.now()).days
    license_code = LicenseSigner.sign(
        machine_code=order["cpu_id"],
        plan_id=order["plan_id"],
        duration_days=total_days,
        private_key_b64=key_row["config_value"],
    )

    # ⚠️ 架构优化：原生 SQL 乐观锁。只有在 status 依然是 'pending' 时才能更新成功
    cursor = conn.execute(
        """UPDATE orders SET status='paid', license_code=?, expire_date=?,
           paid_at=datetime('now','localtime'), transaction_id=?
           WHERE id=? AND status='pending'""",
        (license_code, expire_date, transaction_id, order["id"]),
    )

    # rowcount > 0 说明抢到了锁，执行插入注册码；rowcount == 0 说明被其他并发请求抢先了
    if cursor.rowcount > 0:
        conn.execute(
            """INSERT INTO licenses (app_id, license_code, cpu_id, plan_id, expire_date, source)
               VALUES (?,?,?,?,?,'payment')""",
            (order["app_id"], license_code, order["cpu_id"], order["plan_id"], expire_date),
        )
        conn.commit()

    return True


# ─── 支付回调 (V3 安全升级版) ───
@router.post("/pay/notify/{channel_code}")
async def payment_notify(channel_code: str, request: Request):
    """统一支付回调入口"""
    import json as _json
    from payment import get_adapter

    with get_db() as conn:
        channel = conn.execute(
            "SELECT channel_type, config FROM payment_channels WHERE channel_code=?",
            (channel_code,),
        ).fetchone()
    if not channel:
        return Response(status_code=404)

    config = _json.loads(channel["config"])
    adapter = get_adapter(channel["channel_type"])
    body = await request.body()

    # ⚠️ V3 升级：提取 Headers 用于验签防重放
    callback_headers = {
        "Wechatpay-Signature": request.headers.get("wechatpay-signature", ""),
        "Wechatpay-Timestamp": request.headers.get("wechatpay-timestamp", ""),
        "Wechatpay-Nonce": request.headers.get("wechatpay-nonce", ""),
        "Wechatpay-Serial": request.headers.get("wechatpay-serial", ""),
    }

    # 验签
    result = adapter.verify_notify(config, body, callback_headers)

    if not result.success or not result.order_no:
        # 规范化 HTTP 错误响应
        status_code = 400
        error_code = getattr(result, "error_code", "FAIL")
        if error_code == "SIGN_ERROR":
            status_code = 401
        elif error_code == "SYSTEM_ERROR":
            status_code = 500

        fail_payload = {"code": error_code, "message": getattr(result, "error_msg", "验签失败")}
        return JSONResponse(status_code=status_code, content=fail_payload)

    # 处理支付成功逻辑
    with get_db() as conn:
        success = _process_order_success(conn, result.order_no, result.transaction_id)
        if not success:
            return JSONResponse(status_code=400, content={"code": "FAIL", "message": "订单不存在"})

    # V3 规范要求成功返回 200 或 204 无 Body
    return Response(status_code=200)


# ─── 主动同步订单 (补偿回调丢失) ───
@router.post("/api/order/sync")
def sync_order(order_no: str = Query(..., min_length=1)):
    """客户端主动同步查询订单状态，用于补偿回调丢失"""
    import json as _json
    from payment import get_adapter

    with get_db() as conn:
        order = conn.execute(
            """SELECT o.*, pc.channel_type, pc.config AS channel_config 
               FROM orders o 
               LEFT JOIN payment_channels pc ON o.payment_channel = pc.channel_code 
               WHERE o.order_no=?""",
            (order_no,)
        ).fetchone()

        if not order:
            return {"success": False, "error": "订单不存在"}

        if order["status"] == 'paid':
            return {"success": True, "data": {"status": "paid", "message": "订单已支付"}}

        if not order["channel_config"]:
            return {"success": False, "error": "支付渠道配置异常"}

        try:
            config = _json.loads(order["channel_config"])
            adapter = get_adapter(order["channel_type"])

            # 主动请求微信 V3 接口查询状态
            status_result = adapter.query_order(config, order_no)

            if status_result.trade_state == "SUCCESS":
                # 补偿发货：复用带乐观锁的安全发卡逻辑
                _process_order_success(conn, order_no, status_result.transaction_id)
                return {"success": True, "data": {"status": "paid", "message": "同步成功，已补偿发货"}}
            else:
                return {"success": True, "data": {"status": order["status"], "trade_state": status_result.trade_state}}

        except Exception as e:
            return {"success": False, "error": f"同步查询异常: {str(e)}"}


# 兼容旧 notify URL（数据库中已有配置指向这些路径）
@router.post("/pay/notify")
async def wechat_notify_compat(request: Request):
    return await payment_notify("wechat", request)


@router.post("/pay/notify/alipay")
async def alipay_notify_compat(request: Request):
    return await payment_notify("alipay", request)