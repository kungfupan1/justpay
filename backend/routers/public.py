"""
公开 API 路由（面向客户端）
"""

import os
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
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
def create_order(req: OrderCreateReq):
    with get_db() as conn:
        # 查应用
        app = conn.execute(
            """SELECT a.id, a.payment_channel_id, pc.channel_code, pc.config AS channel_config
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

    return {
        "success": True,
        "data": {
            "order_no": order_no,
            "payment_channel": app["channel_code"] or "",
            "code_url": f"{os.getenv('BASE_URL', '')}/pay/{order_no}",  # TODO: 对接真实支付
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
@router.post("/pay/notify")
async def wechat_notify():
    # TODO: 对接微信支付回调验签
    return "<xml><return_code><![CDATA[SUCCESS]]></return_code></xml>"


@router.post("/pay/notify/alipay")
async def alipay_notify():
    # TODO: 对接支付宝回调验签
    return "success"
