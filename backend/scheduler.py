"""
过期订单定时清理任务

使用 threading.Timer 实现轻量自调度，零额外依赖。
启动后在后台线程中每 5 分钟执行一次，清理超过 30 分钟未支付的 pending 订单。
"""

import json
import logging
import threading
from datetime import datetime

from database import get_db

logger = logging.getLogger("scheduler")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())

# ─── 可调参数 ───
INTERVAL_SECONDS = 5 * 60   # 执行间隔：5 分钟
EXPIRE_MINUTES = 30          # 超过此时间未支付视为过期
BATCH_LIMIT = 100             # 每批最多处理条数
HTTP_TIMEOUT = 5             # 单次调第三方接口的超时秒数


def _close_expired_orders():
    """查出一批过期 pending 订单，逐个调第三方关单，然后批量改状态"""
    try:
        with get_db() as conn:
            rows = conn.execute(
                """SELECT o.id, o.order_no, o.payment_channel,
                          pc.channel_type, pc.config AS channel_config
                   FROM orders o
                   LEFT JOIN payment_channels pc ON o.payment_channel = pc.channel_code
                   WHERE o.status = 'pending'
                     AND o.created_at < datetime('now','localtime', ?)
                   ORDER BY o.created_at
                   LIMIT ?""",
                (f"-{EXPIRE_MINUTES} minutes", BATCH_LIMIT),
            ).fetchall()

            if not rows:
                return

            order_ids = []
            for row in rows:
                order_ids.append(row["id"])
                # 尝试调第三方关单（失败不影响本地状态变更）
                if row["channel_type"] and row["channel_config"]:
                    try:
                        config = json.loads(row["channel_config"])
                        from payment import get_adapter

                        adapter = get_adapter(row["channel_type"])
                        adapter.close_order(config, row["order_no"])
                    except Exception as e:
                        logger.warning(
                            "关单通知第三方失败 order_no=%s: %s",
                            row["order_no"], e,
                        )

            # 批量改状态
            placeholders = ",".join("?" * len(order_ids))
            conn.execute(
                f"UPDATE orders SET status='closed', updated_at=datetime('now','localtime') "
                f"WHERE id IN ({placeholders}) AND status='pending'",
                order_ids,
            )
            conn.commit()

            logger.info("已清理 %d 条过期订单", len(order_ids))

    except Exception as e:
        logger.error("清理过期订单异常: %s", e, exc_info=True)


def _run_loop():
    """自调度：执行一次后设定下一轮定时器"""
    _close_expired_orders()
    timer = threading.Timer(INTERVAL_SECONDS, _run_loop)
    timer.daemon = True  # 主进程退出时自动终止
    timer.start()


def start_scheduler():
    """入口：启动后台清理调度（仅调用一次）"""
    timer = threading.Timer(INTERVAL_SECONDS, _run_loop)
    timer.daemon = True
    timer.start()
    logger.info("订单清理调度已启动 (间隔%ds, 过期%d分钟)", INTERVAL_SECONDS, EXPIRE_MINUTES)
