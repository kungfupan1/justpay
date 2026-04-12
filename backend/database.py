"""
SQLite 数据库管理

使用内置 sqlite3，零配置，数据文件存放在 backend/data/license.db
"""

import sqlite3
import os
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "license.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS apps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_code TEXT UNIQUE NOT NULL,
    app_name TEXT NOT NULL,
    description TEXT,
    payment_channel_id INTEGER DEFAULT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS payment_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_code TEXT UNIQUE NOT NULL,
    channel_name TEXT NOT NULL,
    channel_type TEXT NOT NULL,
    config TEXT NOT NULL DEFAULT '{}',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS license_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_id INTEGER NOT NULL,
    plan_code TEXT NOT NULL,
    plan_name TEXT NOT NULL,
    price REAL NOT NULL,
    duration_days INTEGER NOT NULL,
    sort_order INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(app_id, plan_code)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT UNIQUE NOT NULL,
    app_id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    cpu_id TEXT,
    amount REAL NOT NULL,
    status TEXT DEFAULT 'pending',
    payment_channel TEXT,
    transaction_id TEXT,
    license_code TEXT,
    expire_date TEXT,
    source TEXT DEFAULT 'payment',
    paid_at TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_order_no ON orders(order_no);

CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_id INTEGER NOT NULL,
    license_code TEXT UNIQUE NOT NULL,
    cpu_id TEXT,
    plan_id INTEGER NOT NULL,
    order_id INTEGER,
    expire_date TEXT NOT NULL,
    source TEXT DEFAULT 'payment',
    is_revoked INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_license_code ON licenses(license_code);
CREATE INDEX IF NOT EXISTS idx_cpu_id ON licenses(cpu_id);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT DEFAULT 'admin',
    last_login_at TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS system_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    config_key TEXT UNIQUE NOT NULL,
    config_value TEXT,
    description TEXT,
    is_secret INTEGER DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);
"""

# ⚠️ 核心修改点：把 V2 的配置项彻底替换为 V3 的全套配置项
INIT_DATA_SQL = """
INSERT OR IGNORE INTO payment_channels (channel_code, channel_name, channel_type, config) VALUES
('wechat', '微信支付', 'wechat_pay', '{"appid": "", "mchid": "", "mch_serial_no": "", "mch_private_key": "", "api_v3_key": "", "wechatpay_public_key_id": "", "wechatpay_public_key": "", "notify_url": ""}'),
('alipay', '支付宝', 'alipay', '{"app_id": "", "private_key": "", "notify_url": ""}');

INSERT OR IGNORE INTO apps (app_code, app_name, description, payment_channel_id) VALUES
('screen_recorder', '录屏王', 'Windows屏幕录制软件', 1);

INSERT OR IGNORE INTO license_plans (app_id, plan_code, plan_name, price, duration_days, sort_order) VALUES
(1, 'single', '单日通行证', 1.99, 1, 1),
(1, 'monthly', '月度授权包', 5.99, 30, 2),
(1, 'yearly', '年度授权包', 19.90, 365, 3),
(1, 'permanent', '永久买断', 39.90, 9999, 4);

INSERT OR IGNORE INTO system_config (config_key, config_value, description, is_secret) VALUES
('license_private_key', '', 'Ed25519私钥(Base64) - 仅服务端使用', 1),
('license_public_key', '', 'Ed25519公钥(Base64) - 硬编码到客户端', 0);

INSERT OR IGNORE INTO admins (username, password_hash, role) VALUES
('admin', '', 'super_admin');
"""


def _migrate(conn):
    """增量迁移：为已有表添加新字段 + 新建表"""
    # 1. 已有表加字段
    for table, column, col_type in [
        ("orders", "refund_status", "TEXT DEFAULT NULL"),
        ("orders", "refund_no", "TEXT DEFAULT NULL"),
        ("orders", "refund_reason", "TEXT DEFAULT NULL"),
    ]:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
        except sqlite3.OperationalError:
            pass

    # 2. 索引
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_order_status ON orders(status)")
    except sqlite3.OperationalError:
        pass

    # 3. 新表：退款记录（支持多次部分退款）
    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_refunds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            out_refund_no TEXT UNIQUE NOT NULL,
            refund_id TEXT,
            refund_amount REAL NOT NULL,
            reason TEXT,
            status TEXT DEFAULT 'refunding',
            created_at TEXT DEFAULT (datetime('now','localtime')),
            updated_at TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_order_refunds_oid ON order_refunds(order_id)")

    # 4. 迁移旧退款数据：把 orders 表中有退款记录的搬到 order_refunds
    try:
        old_refunds = conn.execute(
            "SELECT id, refund_no, refund_reason FROM orders WHERE refund_no IS NOT NULL AND refund_no != ''"
        ).fetchall()
        for row in old_refunds:
            exists = conn.execute(
                "SELECT 1 FROM order_refunds WHERE order_id=?", (row["id"],)
            ).fetchone()
            if not exists:
                conn.execute(
                    """INSERT INTO order_refunds (order_id, out_refund_no, refund_amount, reason, status)
                       VALUES (?,?,?,?,?)""",
                    (row["id"], row["refund_no"], 0, row["refund_reason"] or "后台手动退款", "refunding"),
                )
    except Exception:
        pass  # 安全忽略


def init_db():
    """初始化数据库表结构和初始数据"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.executescript(SCHEMA_SQL)
    conn.executescript(INIT_DATA_SQL)
    _migrate(conn)
    conn.close()
    print(f"[DB] 数据库已初始化: {DB_PATH}")


@contextmanager
def get_db():
    """获取数据库连接（上下文管理器）"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_conn():
    """获取数据库连接（非依赖注入场景用）"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
    finally:
        conn.close()