"""
支付适配器基类

所有支付渠道实现必须继承 PaymentAdapter 并实现 4 个抽象方法：
- create_order: 调用第三方统一下单 API
- verify_notify: 验证回调签名
- build_success_response: 返回第三方要求的成功响应
- build_fail_response: 返回第三方要求的失败响应
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CreateOrderResult:
    code_url: str  # 返回给客户端的支付链接/二维码内容


@dataclass
class NotifyResult:
    success: bool  # 验签是否通过
    order_no: str = ""  # 商户订单号
    transaction_id: str = ""  # 第三方交易号


class PaymentAdapter(ABC):
    @abstractmethod
    def create_order(self, config: dict, order_no: str, amount: float,
                     description: str, notify_url: str,
                     client_ip: str) -> CreateOrderResult:
        """调用第三方支付统一下单 API"""

    @abstractmethod
    def verify_notify(self, config: dict, body: bytes) -> NotifyResult:
        """验证回调签名，返回标准化结果"""

    @abstractmethod
    def build_success_response(self) -> any:
        """返回第三方要求成功响应格式"""

    @abstractmethod
    def build_fail_response(self, message: str = "") -> any:
        """返回第三方要求失败响应格式"""
