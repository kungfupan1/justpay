"""
支付适配器注册表

新增支付方式只需：
1. 新建 adapter 文件，继承 PaymentAdapter
2. 在 _ADAPTERS 注册一行
3. 路由代码零改动
"""

from payment.base import PaymentAdapter, CreateOrderResult, NotifyResult
from payment.wechat_native import WechatNativeAdapter

_ADAPTERS: dict[str, PaymentAdapter] = {
    "wechat_pay": WechatNativeAdapter(),
}


def get_adapter(channel_type: str) -> PaymentAdapter:
    adapter = _ADAPTERS.get(channel_type)
    if not adapter:
        raise ValueError(f"不支持的支付渠道类型: {channel_type}")
    return adapter


def get_notify_url_pattern(channel_code: str, base_url: str) -> str:
    """生成统一格式的回调地址"""
    return f"{base_url.rstrip('/')}/pay/notify/{channel_code}"
