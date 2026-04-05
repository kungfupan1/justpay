#!/usr/bin/env python3
"""
生成 Ed25519 密钥对

使用方法: python scripts/generate_keys.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from shared.crypto.license_signer import LicenseSigner


def main():
    private_key, public_key = LicenseSigner.generate_key_pair()

    print("=" * 60)
    print("Ed25519 密钥对已生成")
    print("=" * 60)
    print(f"\nPrivate Key (存入 system_config.license_private_key):")
    print(f"  {private_key}")
    print(f"\nPublic Key (存入 system_config.license_public_key):")
    print(f"  {public_key}")
    print(f"\n⚠️  私钥务必保密！仅服务端使用。")
    print(f"    公钥可硬编码到客户端用于验签。")
    print("=" * 60)


if __name__ == '__main__':
    main()
