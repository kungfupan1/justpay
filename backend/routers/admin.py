"""
管理后台 API 路由
"""

import json
import os
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from typing import Optional

from database import get_db
from auth import get_current_admin, generate_token
from crypto.license_signer import LicenseSigner
from crypto.machine_code import parse_machine_code

# 需要鉴权的管理路由
router = APIRouter(prefix="/admin", dependencies=[Depends(get_current_admin)])

# 不需要鉴权的认证路由
auth_router = APIRouter()


# ═══════════════════════════════════════
# 认证
# ═══════════════════════════════════════
class LoginReq(BaseModel):
    username: str
    password: str


@auth_router.post("/admin/login")
def login(req: LoginReq):
    from werkzeug.security import check_password_hash, generate_password_hash

    with get_db() as conn:
        admin = conn.execute(
            "SELECT * FROM admins WHERE username=?", (req.username,)
        ).fetchone()

    if not admin:
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    # 首次登录：密码为空时自动设置
    if not admin["password_hash"]:
        with get_db() as conn:
            conn.execute(
                "UPDATE admins SET password_hash=? WHERE id=?",
                (generate_password_hash(req.password), admin["id"]),
            )
            conn.commit()
    elif not check_password_hash(admin["password_hash"], req.password):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = generate_token(admin["id"], admin["username"], admin["role"])

    with get_db() as conn:
        conn.execute(
            "UPDATE admins SET last_login_at=datetime('now','localtime') WHERE id=?",
            (admin["id"],),
        )
        conn.commit()

    return {
        "code": 200,
        "data": {
            "token": token,
            "admin": {"id": admin["id"], "username": admin["username"], "role": admin["role"]},
        },
    }


@auth_router.get("/admin/profile")
def profile(admin: dict = Depends(get_current_admin)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, username, role, last_login_at, created_at FROM admins WHERE id=?",
            (admin["admin_id"],),
        ).fetchone()
    return {"code": 200, "data": dict(row)}


# ═══════════════════════════════════════
# 应用管理
# ═══════════════════════════════════════
@router.get("/apps")
def list_apps():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT a.*, pc.channel_name
               FROM apps a LEFT JOIN payment_channels pc ON a.payment_channel_id=pc.id
               ORDER BY a.id"""
        ).fetchall()
    return {"code": 200, "data": [dict(r) for r in rows]}


class AppCreateReq(BaseModel):
    app_code: str
    app_name: str
    description: str = ""
    payment_channel_id: Optional[int] = None
    is_active: bool = True


@router.post("/apps")
def create_app(req: AppCreateReq):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO apps (app_code,app_name,description,payment_channel_id,is_active) VALUES (?,?,?,?,?)",
            (req.app_code, req.app_name, req.description, req.payment_channel_id, int(req.is_active)),
        )
        conn.commit()
    return {"code": 200, "message": "创建成功"}


class AppUpdateReq(BaseModel):
    app_code: Optional[str] = None
    app_name: Optional[str] = None
    description: Optional[str] = None
    payment_channel_id: Optional[int] = None
    is_active: Optional[bool] = None


@router.put("/apps/{app_id}")
def update_app(app_id: int, req: AppUpdateReq):
    fields, vals = [], []
    for k in ["app_code", "app_name", "description", "payment_channel_id"]:
        v = getattr(req, k)
        if v is not None:
            fields.append(f"{k}=?")
            vals.append(v)
    if req.is_active is not None:
        fields.append("is_active=?")
        vals.append(int(req.is_active))
    if not fields:
        raise HTTPException(400, "无更新字段")
    vals.append(app_id)
    with get_db() as conn:
        conn.execute(f"UPDATE apps SET {','.join(fields)} WHERE id=?", vals)
        conn.commit()
    return {"code": 200, "message": "更新成功"}


@router.delete("/apps/{app_id}")
def delete_app(app_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM apps WHERE id=?", (app_id,))
        conn.commit()
    return {"code": 200, "message": "删除成功"}


# ═══════════════════════════════════════
# 方案管理
# ═══════════════════════════════════════
@router.get("/plans")
def list_plans(app_id: Optional[int] = None):
    sql = """SELECT lp.*, a.app_name FROM license_plans lp LEFT JOIN apps a ON lp.app_id=a.id"""
    params = []
    if app_id is not None:
        sql += " WHERE lp.app_id=?"
        params.append(app_id)
    sql += " ORDER BY lp.sort_order, lp.id"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"code": 200, "data": [dict(r) for r in rows]}


class PlanCreateReq(BaseModel):
    app_id: int
    plan_code: str
    plan_name: str
    price: float
    duration_days: int
    sort_order: int = 0
    is_active: bool = True


@router.post("/plans")
def create_plan(req: PlanCreateReq):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO license_plans (app_id,plan_code,plan_name,price,duration_days,sort_order,is_active) VALUES (?,?,?,?,?,?,?)",
            (req.app_id, req.plan_code, req.plan_name, req.price, req.duration_days, req.sort_order, int(req.is_active)),
        )
        conn.commit()
    return {"code": 200, "message": "创建成功"}


class PlanUpdateReq(BaseModel):
    app_id: Optional[int] = None
    plan_code: Optional[str] = None
    plan_name: Optional[str] = None
    price: Optional[float] = None
    duration_days: Optional[int] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


@router.put("/plans/{plan_id}")
def update_plan(plan_id: int, req: PlanUpdateReq):
    fields, vals = [], []
    for k in ["app_id", "plan_code", "plan_name", "price", "duration_days", "sort_order"]:
        v = getattr(req, k)
        if v is not None:
            fields.append(f"{k}=?")
            vals.append(v)
    if req.is_active is not None:
        fields.append("is_active=?")
        vals.append(int(req.is_active))
    if not fields:
        raise HTTPException(400, "无更新字段")
    vals.append(plan_id)
    with get_db() as conn:
        conn.execute(f"UPDATE license_plans SET {','.join(fields)} WHERE id=?", vals)
        conn.commit()
    return {"code": 200, "message": "更新成功"}


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM license_plans WHERE id=?", (plan_id,))
        conn.commit()
    return {"code": 200, "message": "删除成功"}


# ═══════════════════════════════════════
# 订单管理
# ═══════════════════════════════════════
@router.get("/orders")
def list_orders(
    page: int = 1, page_size: int = 20,
    app_id: Optional[int] = None, status: Optional[str] = None, order_no: Optional[str] = None,
    source: Optional[str] = "payment",
):
    conds, params = [], []
    if app_id is not None:
        conds.append("o.app_id=?"); params.append(app_id)
    if status:
        conds.append("o.status=?"); params.append(status)
    if order_no:
        conds.append("o.order_no LIKE ?"); params.append(f"%{order_no}%")
    if source:
        conds.append("o.source=?"); params.append(source)

    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    offset = (page - 1) * page_size

    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) c FROM orders o {where}", params).fetchone()["c"]
        rows = conn.execute(
            f"""SELECT o.*, a.app_name, lp.plan_name, pc.channel_name
                FROM orders o
                LEFT JOIN apps a ON o.app_id=a.id
                LEFT JOIN license_plans lp ON o.plan_id=lp.id
                LEFT JOIN payment_channels pc ON o.payment_channel=pc.channel_code
                {where} ORDER BY o.id DESC LIMIT ? OFFSET ?""",
            params + [page_size, offset],
        ).fetchall()

    return {"code": 200, "data": {"items": [dict(r) for r in rows], "total": total, "page": page, "page_size": page_size}}


@router.get("/orders/{order_id}")
def get_order(order_id: int):
    with get_db() as conn:
        row = conn.execute(
            """SELECT o.*, a.app_name, lp.plan_name, pc.channel_name
               FROM orders o
               LEFT JOIN apps a ON o.app_id=a.id
               LEFT JOIN license_plans lp ON o.plan_id=lp.id
               LEFT JOIN payment_channels pc ON o.payment_channel=pc.channel_code
               WHERE o.id=?""",
            (order_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "订单不存在")
    return {"code": 200, "data": dict(row)}


@router.post("/orders/{order_id}/close")
def close_order(order_id: int):
    """
    后台手动关闭待支付订单
    同步调用微信 V3 的关闭订单接口，释放二维码状态
    """
    from payment import get_adapter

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

        if order["status"] != "pending":
            raise HTTPException(400, f"只能关闭待支付的订单，当前状态: {order['status']}")

        if not order["channel_config"]:
            raise HTTPException(400, "支付渠道配置异常")

        try:
            config = json.loads(order["channel_config"])
            adapter = get_adapter(order["channel_type"])

            # 1. 尝试调用第三方（如微信V3）关闭订单接口
            try:
                adapter.close_order(config, order["order_no"])
            except Exception as e:
                # 微信端可能订单已经自然过期或者还未扫码，这里只记录警告，不阻断本地数据库状态变更
                print(f"[Admin] 第三方关闭订单提示: {e}")

            # 2. 更新本地数据库订单状态为已关闭
            conn.execute(
                "UPDATE orders SET status='closed', updated_at=datetime('now','localtime') WHERE id=? AND status='pending'",
                (order_id,)
            )
            conn.commit()
        except Exception as e:
            raise HTTPException(500, f"关闭订单失败: {str(e)}")

    return {"code": 200, "message": "订单已成功关闭"}
# ═══════════════════════════════════════
# 支付渠道管理
# ═══════════════════════════════════════
@router.get("/channels")
def list_channels():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM payment_channels ORDER BY id").fetchall()
    return {"code": 200, "data": [dict(r) for r in rows]}


class ChannelCreateReq(BaseModel):
    channel_code: str
    channel_name: str
    channel_type: str
    config: dict = {}
    is_active: bool = True


def _fill_notify_url(config: dict, channel_code: str):
    """如果 notify_url 为空，根据 BASE_URL 和渠道编码自动填充"""
    if config.get("notify_url"):
        return
    base = os.getenv("BASE_URL", "").rstrip("/")
    if not base:
        return
    config["notify_url"] = f"{base}/pay/notify/{channel_code}"


@router.post("/channels")
def create_channel(req: ChannelCreateReq):
    _fill_notify_url(req.config, req.channel_code)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO payment_channels (channel_code,channel_name,channel_type,config,is_active) VALUES (?,?,?,?,?)",
            (req.channel_code, req.channel_name, req.channel_type, json.dumps(req.config), int(req.is_active)),
        )
        conn.commit()
    return {"code": 200, "message": "创建成功"}


class ChannelUpdateReq(BaseModel):
    channel_code: Optional[str] = None
    channel_name: Optional[str] = None
    channel_type: Optional[str] = None
    config: Optional[dict] = None
    is_active: Optional[bool] = None


@router.put("/channels/{channel_id}")
def update_channel(channel_id: int, req: ChannelUpdateReq):
    fields, vals = [], []
    for k in ["channel_code", "channel_name", "channel_type"]:
        v = getattr(req, k)
        if v is not None:
            fields.append(f"{k}=?"); vals.append(v)
    if req.config is not None:
        # 兜底补 notify_url
        ch_code = req.channel_code
        if not ch_code:
            with get_db() as conn:
                row = conn.execute("SELECT channel_code FROM payment_channels WHERE id=?", (channel_id,)).fetchone()
                ch_code = row["channel_code"] if row else ""
        _fill_notify_url(req.config, ch_code)
        fields.append("config=?"); vals.append(json.dumps(req.config))
    if req.is_active is not None:
        fields.append("is_active=?"); vals.append(int(req.is_active))
    if not fields:
        raise HTTPException(400, "无更新字段")
    vals.append(channel_id)
    with get_db() as conn:
        conn.execute(f"UPDATE payment_channels SET {','.join(fields)} WHERE id=?", vals)
        conn.commit()
    return {"code": 200, "message": "更新成功"}


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: int):
    with get_db() as conn:
        ref = conn.execute("SELECT COUNT(*) c FROM apps WHERE payment_channel_id=?", (channel_id,)).fetchone()["c"]
        if ref > 0:
            raise HTTPException(400, f"有 {ref} 个应用引用此渠道，无法删除")
        conn.execute("DELETE FROM payment_channels WHERE id=?", (channel_id,))
        conn.commit()
    return {"code": 200, "message": "删除成功"}


# ═══════════════════════════════════════
# 系统配置
# ═══════════════════════════════════════
@router.get("/config/base_url")
def get_base_url():
    return {"code": 200, "data": {"base_url": os.getenv("BASE_URL", "")}}


@router.get("/config")
def list_config():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM system_config ORDER BY id").fetchall()
    data = []
    for r in rows:
        d = dict(r)
        if d.get("is_secret"):
            d["config_value"] = "******"
        data.append(d)
    return {"code": 200, "data": data}


class ConfigUpdateReq(BaseModel):
    config_key: str
    config_value: str


@router.put("/config")
def update_config(req: ConfigUpdateReq):
    with get_db() as conn:
        n = conn.execute(
            "UPDATE system_config SET config_value=? WHERE config_key=?",
            (req.config_value, req.config_key),
        ).rowcount
        conn.commit()
    if n == 0:
        raise HTTPException(404, "配置项不存在")
    return {"code": 200, "message": "更新成功"}


# ═══════════════════════════════════════
# 注册码生成器 ★
# ═══════════════════════════════════════
@router.get("/keygen/plans")
def keygen_plans(app_code: Optional[str] = None):
    sql = """SELECT lp.id, lp.plan_code, lp.plan_name, lp.price, lp.duration_days, a.app_name, a.app_code
             FROM license_plans lp JOIN apps a ON lp.app_id=a.id WHERE lp.is_active=1 AND a.is_active=1"""
    params = []
    if app_code:
        sql += " AND a.app_code=?"
        params.append(app_code)
    sql += " ORDER BY lp.sort_order"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"code": 200, "data": [dict(r) for r in rows]}


class KeygenReq(BaseModel):
    app_code: str
    machine_code: str
    plan_id: int


@router.post("/keygen/generate")
def generate_license(req: KeygenReq):
    raw_machine_code = parse_machine_code(req.machine_code)

    with get_db() as conn:
        plan = conn.execute(
            """SELECT lp.id, lp.plan_name, lp.duration_days, lp.price, lp.app_id, a.app_code
               FROM license_plans lp JOIN apps a ON lp.app_id=a.id
               WHERE lp.id=? AND a.app_code=?""",
            (req.plan_id, req.app_code),
        ).fetchone()
        if not plan:
            raise HTTPException(404, "方案不存在")

        key_row = conn.execute(
            "SELECT config_value FROM system_config WHERE config_key='license_private_key'"
        ).fetchone()
        if not key_row or not key_row["config_value"]:
            raise HTTPException(500, "私钥未配置，请先生成密钥对")

        # Ed25519 签名生成注册码
        duration_days = plan["duration_days"]

        # 叠加已有授权：同一机器码+同一应用，取最晚到期日再叠加
        existing = conn.execute(
            "SELECT expire_date FROM licenses WHERE cpu_id=? AND app_id=? AND is_revoked=0 ORDER BY expire_date DESC LIMIT 1",
            (raw_machine_code, plan["app_id"]),
        ).fetchone()
        if existing and existing["expire_date"]:
            existing_date = datetime.strptime(existing["expire_date"], "%Y-%m-%d")
            base_date = max(existing_date, datetime.now())
        else:
            base_date = datetime.now()
        expire_date = (base_date + timedelta(days=duration_days)).strftime("%Y-%m-%d")

        # 签名用叠加后的总天数
        total_days = (base_date + timedelta(days=duration_days) - datetime.now()).days
        license_code = LicenseSigner.sign(
            machine_code=raw_machine_code,
            plan_id=req.plan_id,
            duration_days=total_days,
            private_key_b64=key_row["config_value"],
        )
        order_no = f"KG-{datetime.now().strftime('%Y%m%d%H%M%S')}-{raw_machine_code[:8]}"

        conn.execute(
            """INSERT INTO orders (order_no, app_id, plan_id, cpu_id, amount, status, license_code, expire_date, source, paid_at)
               VALUES (?,?,?,0,?,'paid',?,?,'keygen',datetime('now','localtime'))""",
            (order_no, plan["app_id"], req.plan_id, plan["price"], license_code, expire_date),
        )
        conn.execute(
            """INSERT INTO licenses (app_id, license_code, cpu_id, plan_id, expire_date, source)
               VALUES (?,?,?,?,?,'keygen')""",
            (plan["app_id"], license_code, raw_machine_code, req.plan_id, expire_date),
        )
        conn.commit()

    return {
        "code": 200,
        "data": {
            "license_code": license_code,
            "plan_name": plan["plan_name"],
            "expire_date": expire_date,
            "order_no": order_no,
        },
    }
