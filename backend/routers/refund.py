"""
退款管理路由（独立模块，不影响已有业务逻辑）

提供四个接口：
- POST /admin/refund/apply           — 申请退款（支持多次部分退款）
- GET  /admin/refund/records         — 查询订单退款记录列表
- POST /admin/refund/sync            — 主动同步退款状态（手动查询进度）
- POST /refund/notify/{channel_code} — 微信退款结果回调通知（无需鉴权）
"""

import json
import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

from database import get_db
from auth import get_current_admin
from payment import get_adapter

# 需要鉴权的管理路由
router = APIRouter(prefix="/admin/refund", dependencies=[Depends(get_current_admin)])

# 不需要鉴权的回调路由（微信服务器主动调用）
notify_router = APIRouter()


# ═══════════════════════════════════════
# 辅助函数：计算订单已退款总额
# ═══════════════════════════════════════
def _calc_refunded_total(conn, order_id: int) -> float:
    """计算某订单在 order_refunds 表中已成功退款的总额（元）"""
    row = conn.execute(
        "SELECT COALESCE(SUM(refund_amount), 0) AS total FROM order_refunds WHERE order_id=? AND status='refunded'",
        (order_id,),
    ).fetchone()
    return float(row["total"])


def _update_order_refund_status(conn, order_id: int, order_amount: float):
    """根据已退款总额更新订单的 refund_status 和 status"""
    refunded_total = _calc_refunded_total(conn, order_id)
    if refunded_total >= order_amount - 0.001:  # 浮点容差
        new_refund_status = "refunded"
        new_order_status = "refunded"
    elif refunded_total > 0:
        new_refund_status = "partial"
        new_order_status = "paid"  # 部分退款仍属于已支付
    else:
        return  # 没有已成功的退款，不更新

    conn.execute(
        "UPDATE orders SET refund_status=?, status=?, updated_at=datetime('now','localtime') WHERE id=?",
        (new_refund_status, new_order_status, order_id),
    )
    conn.commit()


# ═══════════════════════════════════════
# 申请退款
# ═══════════════════════════════════════
class RefundApplyReq(BaseModel):
    order_id: int
    refund_amount: Optional[float] = None  # 不传或为空则退剩余全部
    refund_reason: str = ""


@router.post("/apply")
def apply_refund(req: RefundApplyReq):
    """
    对已支付订单发起退款（支持多次部分退款）。
    自动计算已退款金额，校验本次退款不超过剩余可退金额。
    """
    with get_db() as conn:
        order = conn.execute(
            """SELECT o.*, pc.channel_type, pc.config AS channel_config
               FROM orders o
               LEFT JOIN payment_channels pc ON o.payment_channel = pc.channel_code
               WHERE o.id=?""",
            (req.order_id,),
        ).fetchone()

        if not order:
            raise HTTPException(404, "订单不存在")

        if order["status"] != "paid":
            raise HTTPException(400, f"只能对已支付订单发起退款，当前状态: {order['status']}")

        if not order["channel_config"]:
            raise HTTPException(400, "支付渠道配置异常，无法退款")

        if order["refund_status"] == "refunded":
            raise HTTPException(400, "该订单已全额退款")

        order_amount = float(order["amount"])
        already_refunded = _calc_refunded_total(conn, req.order_id)
        remaining = round(order_amount - already_refunded, 2)

        if remaining <= 0:
            raise HTTPException(400, "该订单可退金额已为 0")

        # 确定本次退款金额
        if req.refund_amount is not None and req.refund_amount > 0:
            refund_amount = round(float(req.refund_amount), 2)
            if refund_amount > remaining + 0.001:
                raise HTTPException(400, f"本次最多可退 {remaining:.2f} 元")
        else:
            refund_amount = remaining  # 默认退剩余全部

        config = json.loads(order["channel_config"])
        adapter = get_adapter(order["channel_type"])

        # 生成退款单号
        out_refund_no = f"RF-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"

        # 元转分
        total_fen = int(Decimal(str(order_amount)) * 100)
        refund_fen = int(Decimal(str(refund_amount)) * 100)

        # 退款通知回调地址
        notify_url = config.get("notify_url", "")
        if notify_url:
            notify_url = notify_url.replace("/pay/notify", "/refund/notify")

        # 调用微信 V3 退款接口
        result = adapter.refund(
            config=config,
            out_refund_no=out_refund_no,
            out_trade_no=order["order_no"],
            total=total_fen,
            refund=refund_fen,
            reason=req.refund_reason or "后台手动退款",
            notify_url=notify_url,
        )

        if not result.success:
            raise HTTPException(500, result.error_msg)

        # 写入退款记录
        conn.execute(
            """INSERT INTO order_refunds (order_id, out_refund_no, refund_id, refund_amount, reason, status)
               VALUES (?,?,?,?,?,?)""",
            (req.order_id, out_refund_no, result.refund_id, refund_amount,
             req.refund_reason or "后台手动退款", "refunding"),
        )

        # 更新订单退款状态（有退款中记录，先标记为 partial）
        if not order["refund_status"]:
            conn.execute(
                "UPDATE orders SET refund_status='partial', updated_at=datetime('now','localtime') WHERE id=?",
                (req.order_id,),
            )
        conn.commit()

    return {
        "code": 200,
        "data": {
            "out_refund_no": out_refund_no,
            "refund_id": result.refund_id,
            "refund_amount": refund_amount,
            "already_refunded": already_refunded,
            "remaining_after": round(remaining - refund_amount, 2),
        },
        "message": "退款申请已提交",
    }


# ═══════════════════════════════════════
# 查询退款记录列表
# ═══════════════════════════════════════
@router.get("/records")
def get_refund_records(order_id: int):
    """获取某订单的所有退款记录"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM order_refunds WHERE order_id=? ORDER BY created_at DESC",
            (order_id,),
        ).fetchall()
        order = conn.execute("SELECT amount FROM orders WHERE id=?", (order_id,)).fetchone()

    if not order:
        raise HTTPException(404, "订单不存在")

    records = [dict(r) for r in rows]
    refunded_total = sum(r["refund_amount"] for r in records if r["status"] == "refunded")

    return {
        "code": 200,
        "data": {
            "order_amount": float(order["amount"]),
            "refunded_total": round(refunded_total, 2),
            "records": records,
        },
    }


# ═══════════════════════════════════════
# 主动同步退款状态
# ═══════════════════════════════════════
@router.post("/sync")
def sync_refund_status(order_id: int):
    """主动查询微信，同步所有退款中的记录状态"""
    with get_db() as conn:
        order = conn.execute(
            """SELECT o.*, pc.channel_type, pc.config AS channel_config
               FROM orders o
               LEFT JOIN payment_channels pc ON o.payment_channel = pc.channel_code
               WHERE o.id=?""",
            (order_id,),
        ).fetchone()

        if not order:
            raise HTTPException(404, "订单不存在")

        if not order["channel_config"]:
            raise HTTPException(400, "支付渠道配置异常")

        config = json.loads(order["channel_config"])
        adapter = get_adapter(order["channel_type"])

        # 查出所有退款中的记录
        pending_refunds = conn.execute(
            "SELECT id, out_refund_no FROM order_refunds WHERE order_id=? AND status='refunding'",
            (order_id,),
        ).fetchall()

        synced = []
        for r in pending_refunds:
            result = adapter.query_refund(config=config, out_refund_no=r["out_refund_no"])
            if result.success and result.status == "SUCCESS":
                # 分转元
                actual_amount = round(result.refund_amount / 100, 2) if result.refund_amount > 0 else 0
                conn.execute(
                    "UPDATE order_refunds SET status='refunded', refund_amount=?, updated_at=datetime('now','localtime') WHERE id=?",
                    (actual_amount, r["id"]),
                )
                synced.append({"out_refund_no": r["out_refund_no"], "status": "SUCCESS", "amount": actual_amount})
            elif result.success:
                synced.append({"out_refund_no": r["out_refund_no"], "status": result.status})

        if synced:
            _update_order_refund_status(conn, order_id, float(order["amount"]))

        conn.commit()

    return {
        "code": 200,
        "data": {"synced": synced},
    }


# ═══════════════════════════════════════
# 退款结果回调通知（微信主动调用，无需鉴权）
# ═══════════════════════════════════════
@notify_router.post("/refund/notify/{channel_code}")
async def refund_notify(channel_code: str, request: Request):
    """
    微信退款结果回调通知
    验签 → 解密 → 根据 out_refund_no 找到退款记录 → 更新状态
    """
    with get_db() as conn:
        channel = conn.execute(
            "SELECT channel_type, config FROM payment_channels WHERE channel_code=?",
            (channel_code,),
        ).fetchone()
    if not channel:
        return Response(status_code=404)

    config = json.loads(channel["config"])
    adapter = get_adapter(channel["channel_type"])
    body = await request.body()

    callback_headers = {
        "Wechatpay-Signature": request.headers.get("wechatpay-signature", ""),
        "Wechatpay-Timestamp": request.headers.get("wechatpay-timestamp", ""),
        "Wechatpay-Nonce": request.headers.get("wechatpay-nonce", ""),
        "Wechatpay-Serial": request.headers.get("wechatpay-serial", ""),
    }

    result = adapter.verify_refund_notify(config, body, callback_headers)

    if not result.success or not result.out_refund_no:
        return JSONResponse(status_code=400, content={"code": "FAIL", "message": result.error_msg})

    with get_db() as conn:
        # 更新对应退款记录
        refund_row = conn.execute(
            "SELECT id, order_id FROM order_refunds WHERE out_refund_no=?",
            (result.out_refund_no,),
        ).fetchone()
        if refund_row:
            conn.execute(
                "UPDATE order_refunds SET status='refunded', updated_at=datetime('now','localtime') WHERE id=?",
                (refund_row["id"],),
            )
            # 重算订单退款状态
            order = conn.execute("SELECT amount FROM orders WHERE id=?", (refund_row["order_id"],)).fetchone()
            if order:
                _update_order_refund_status(conn, refund_row["order_id"], float(order["amount"]))
            conn.commit()

    return Response(status_code=200)
