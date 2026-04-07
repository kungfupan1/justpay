"""
公开 API 路由（面向客户端）
"""

import os
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

from database import get_db
from crypto.license_signer import LicenseSigner
from crypto.license_verifier import LicenseVerifier
from crypto.machine_code import parse_machine_code

router = APIRouter()


# ─── 获取方案 ───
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


# ─── 创建订单 ───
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


# ─── 查询订单 ───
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


# ─── 验证注册码 ───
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


# ─── 支付回调 ───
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

    # 验签
    result = adapter.verify_notify(config, body)
    if not result.success or not result.order_no:
        return Response(content=adapter.build_fail_response("验签失败"),
                        media_type="application/xml")

    # 处理支付成功
    with get_db() as conn:
        order = conn.execute(
            "SELECT * FROM orders WHERE order_no=?", (result.order_no,)
        ).fetchone()
        if not order:
            return Response(content=adapter.build_fail_response("订单不存在"),
                            media_type="application/xml")

        # 幂等：已处理过的直接返回成功
        if order["status"] == "paid":
            return Response(content=adapter.build_success_response(),
                            media_type="application/xml")

        # 查方案信息（生成注册码需要 duration_days）
        plan = conn.execute(
            "SELECT duration_days FROM license_plans WHERE id=?", (order["plan_id"],)
        ).fetchone()

        # 生成注册码（复用 LicenseSigner，逻辑同 keygen）
        key_row = conn.execute(
            "SELECT config_value FROM system_config WHERE config_key='license_private_key'"
        ).fetchone()

        license_code = LicenseSigner.sign(
            machine_code=order["cpu_id"],
            plan_id=order["plan_id"],
            duration_days=plan["duration_days"],
            private_key_b64=key_row["config_value"],
        )
        expire_date = (datetime.now() + timedelta(days=plan["duration_days"])).strftime("%Y-%m-%d")

        # 更新订单
        conn.execute(
            """UPDATE orders SET status='paid', license_code=?, expire_date=?,
               paid_at=datetime('now','localtime'), transaction_id=?
               WHERE id=?""",
            (license_code, expire_date, result.transaction_id, order["id"]),
        )
        # 写入 licenses 表
        conn.execute(
            """INSERT INTO licenses (app_id, license_code, cpu_id, plan_id, expire_date, source)
               VALUES (?,?,?,?,?,'payment')""",
            (order["app_id"], license_code, order["cpu_id"],
             order["plan_id"], expire_date),
        )
        conn.commit()

    return Response(content=adapter.build_success_response(),
                    media_type="application/xml")


# 兼容旧 notify URL（数据库中已有配置指向这些路径）
@router.post("/pay/notify")
async def wechat_notify_compat(request: Request):
    return await payment_notify("wechat", request)


@router.post("/pay/notify/alipay")
async def alipay_notify_compat(request: Request):
    return await payment_notify("alipay", request)
