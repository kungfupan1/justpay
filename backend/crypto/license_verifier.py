"""
Ed25519 验签模块（客户端/服务端共用）

核心概念:
- 这是验签(Verify)操作，不是解密(Decrypt)
- 只需要公钥即可验签
- 攻击者拥有公钥无法伪造签名
"""

import base64
import struct
from datetime import datetime
from typing import Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature


class LicenseVerifier:
    """注册码验签器"""

    DATA_LENGTH = 14
    SIGNATURE_LENGTH = 64
    TOTAL_LENGTH = 78
    PREFIX = "REC-"

    @staticmethod
    def verify(license_code: str, public_key_b64: str) -> dict:
        """
        验证注册码（纯离线验签）

        参数:
            license_code: 注册码字符串（以REC-开头）
            public_key_b64: Base64编码的Ed25519公钥

        返回:
            {
                "valid": bool,
                "plan_id": int,
                "expire_date": str,
                "expire_ts": int,
                "days_left": int,
                "message": str
            }
        """
        try:
            # 1. 检查前缀
            if not license_code.startswith(LicenseVerifier.PREFIX):
                return {"valid": False, "message": "注册码格式错误：缺少前缀"}

            # 2. Base64解码
            encoded = license_code[4:]
            encoded = encoded.replace('-', '+').replace('_', '/')
            padding = 4 - len(encoded) % 4
            if padding != 4:
                encoded += '=' * padding

            full_data = base64.b64decode(encoded)

            # 3. 检查长度
            if len(full_data) != LicenseVerifier.TOTAL_LENGTH:
                return {"valid": False, "message": f"注册码长度错误：{len(full_data)}"}

            # 4. 提取字段
            version = full_data[0]
            plan_id = full_data[1]
            expire_ts = struct.unpack('>I', full_data[10:14])[0]
            signature = full_data[14:78]

            # 5. 检查版本
            if version != 3:
                return {"valid": False, "message": f"注册码版本不支持：v{version}"}

            # 6. 验签
            public_bytes = base64.b64decode(public_key_b64)
            public_key = Ed25519PublicKey.from_public_bytes(public_bytes)

            data_signed = full_data[:14]

            try:
                public_key.verify(signature, data_signed)
            except InvalidSignature:
                return {"valid": False, "message": "注册码签名无效"}

            # 7. 检查到期时间
            expire_date = datetime.fromtimestamp(expire_ts)
            now = datetime.now()
            days_left = (expire_date - now).days

            if days_left <= 0:
                return {
                    "valid": False,
                    "message": "注册码已过期",
                    "expire_date": expire_date.strftime("%Y-%m-%d")
                }

            # 8. 返回成功结果
            return {
                "valid": True,
                "plan_id": plan_id,
                "expire_date": expire_date.strftime("%Y-%m-%d"),
                "expire_ts": expire_ts,
                "days_left": days_left,
                "message": "验签成功"
            }

        except Exception as e:
            return {"valid": False, "message": f"注册码解析错误：{str(e)}"}

    @staticmethod
    def quick_verify(license_code: str, public_key_b64: str) -> bool:
        """快速验签（只返回是否有效）"""
        result = LicenseVerifier.verify(license_code, public_key_b64)
        return result.get("valid", False)
