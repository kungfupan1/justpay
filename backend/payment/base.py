"""
支付适配器基类

所有支付渠道实现必须继承 PaymentAdapter 并实现 4 个抽象方法：
- create_order: 调用第三方统一下单 API
- verify_notify: 验证回调签名
- build_success_response: 返回第三方要求的成功响应
- build_fail_response: 返回第三方要求的失败响应

可选实现方法（用于高级功能）：
- close_order: 关闭未支付订单
- query_order: 主动查询订单状态
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class CreateOrderResult:
    code_url: str  # 返回给客户端的支付链接/二维码内容


@dataclass
class NotifyResult:
    success: bool  # 验签及业务处理是否成功
    order_no: str = ""  # 商户订单号
    transaction_id: str = ""  # 第三方交易号
    error_code: str = ""  # 新增：错误码（如 SIGN_ERROR, SYSTEM_ERROR 等），用于外层区分 HTTP 状态码
    error_msg: str = ""   # 新增：详细错误信息


@dataclass
class OrderStatus:
    """新增：用于主动查询订单状态的结果类"""
    trade_state: str           # 支付状态 (如 SUCCESS, NOTPAY, CLOSED 等)
    transaction_id: str = ""   # 第三方交易号
    success_time: str = ""     # 支付完成时间


@dataclass
class RefundResult:
    """退款申请结果"""
    success: bool              # 退款申请是否成功
    refund_id: str = ""        # 微信退款单号
    out_refund_no: str = ""    # 商户退款单号
    status: str = ""           # 退款状态 (PROCESSING, SUCCESS, CLOSED, ABNORMAL)
    refund_amount: int = 0     # 退款金额（分），由 query_refund 从微信返回
    error_msg: str = ""        # 失败原因


class PaymentAdapter(ABC):
    @abstractmethod
    def create_order(self, config: dict, order_no: str, amount: float,
                     description: str, notify_url: str,
                     client_ip: str) -> CreateOrderResult:
        """调用第三方支付统一下单 API"""

    @abstractmethod
    def verify_notify(self, config: dict, body: bytes, headers: Optional[dict] = None) -> NotifyResult:
        """验证回调签名，返回标准化结果。V3 增加了 Headers 的支持"""

    @abstractmethod
    def build_success_response(self) -> any:
        """返回第三方要求成功响应格式"""

    @abstractmethod
    def build_fail_response(self, message: str = "") -> any:
        """返回第三方要求失败响应格式"""

    # --- 以下为新增的可选扩展方法 ---

    def close_order(self, config: dict, order_no: str):
        """关闭未支付订单。如果子类不实现则抛出异常"""
        raise NotImplementedError("该支付渠道暂不支持关闭订单功能")

    def query_order(self, config: dict, order_no: str) -> OrderStatus:
        """主动查询订单状态。如果子类不实现则抛出异常"""
        raise NotImplementedError("该支付渠道暂不支持主动查询订单状态")

    def refund(self, config: dict, out_refund_no: str, out_trade_no: str,
               total: int, refund: int, reason: str = "",
               notify_url: str = "") -> RefundResult:
        """申请退款。如果子类不实现则抛出异常"""
        raise NotImplementedError("该支付渠道暂不支持退款功能")

    def query_refund(self, config: dict, out_refund_no: str) -> RefundResult:
        """查询退款状态。如果子类不实现则抛出异常"""
        raise NotImplementedError("该支付渠道暂不支持查询退款状态")

    def verify_refund_notify(self, config: dict, body: bytes, headers: Optional[dict] = None) -> RefundResult:
        """验证退款回调签名，返回标准化结果。如果子类不实现则抛出异常"""
        raise NotImplementedError("该支付渠道暂不支持退款回调通知")