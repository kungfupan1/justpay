"""
Ed25519 签名模块（服务端专用）

核心概念:
- 这是签名(Sign)操作，不是加密(Encrypt)
- 私钥用于签名，公钥用于验签
- 私钥绝对不能泄露给客户端
"""

import base64
import struct
from datetime import datetime, timedelta
from typing import Tuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization


class LicenseSigner:
    """注册码签名器 - 服务端使用"""

    VERSION = 3
    DATA_LENGTH = 14       # 版本(1) + 方案(1) + CPU哈希(8) + 时间戳(4)
    SIGNATURE_LENGTH = 64  # Ed25519签名固定64字节
    TOTAL_LENGTH = 78      # DATA_LENGTH + SIGNATURE_LENGTH

    @staticmethod
    def generate_key_pair() -> Tuple[str, str]:
        """
        生成Ed25519密钥对

        返回: (private_key_base64, public_key_base64)
        """
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption()
        )

        public_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw
        )

        return (
            base64.b64encode(private_bytes).decode('utf-8'),
            base64.b64encode(public_bytes).decode('utf-8')
        )

    @staticmethod
    def sign(machine_code: str, plan_id: int, duration_days: int,
             private_key_b64: str) -> str:
        """
        生成注册码（对数据进行签名）

        参数:
            machine_code: 用户机器码（16+字符十六进制）
            plan_id: 方案ID（1-255）
            duration_days: 有效期天数
            private_key_b64: Base64编码的Ed25519私钥

        返回:
            格式化的注册码字符串，以 "REC-" 开头
        """
        # 1. 解析私钥
        private_bytes = base64.b64decode(private_key_b64)
        private_key = Ed25519PrivateKey.from_private_bytes(private_bytes)

        # 2. 处理机器码：取前16字符，转为8字节
        clean_code = machine_code.replace('-', '').upper()
        if len(clean_code) < 16:
            clean_code = clean_code.ljust(16, '0')
        cpu_hash_bytes = bytes.fromhex(clean_code[:16])

        # 3. 计算到期时间戳
        expire_date = datetime.now() + timedelta(days=duration_days)
        expire_ts = int(expire_date.timestamp())

        # 4. 组装待签名数据（14字节）
        data_to_sign = bytes([
            LicenseSigner.VERSION,
            plan_id
        ]) + cpu_hash_bytes + struct.pack('>I', expire_ts)

        # 5. Ed25519签名
        signature = private_key.sign(data_to_sign)

        # 6. 合成完整数据
        full_data = data_to_sign + signature

        # 7. Base64编码（URL安全）
        encoded = base64.b64encode(full_data).decode('utf-8')
        encoded = encoded.replace('+', '-').replace('/', '_')

        # 8. 添加前缀
        return f"REC-{encoded}"

    @staticmethod
    def verify_signature(license_code: str, public_key_b64: str) -> dict:
        """验证注册码签名（服务端调试用）"""
        from shared.crypto.license_verifier import LicenseVerifier
        return LicenseVerifier.verify(license_code, public_key_b64)
