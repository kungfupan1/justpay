#!/usr/bin/env python3
"""
重置管理员密码

使用方法: python scripts/reset_admin_password.py <username> <new_password>
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from werkzeug.security import generate_password_hash
from shared.database.models import get_connection


def main():
    if len(sys.argv) < 3:
        print("用法: python reset_admin_password.py <username> <new_password>")
        sys.exit(1)

    username = sys.argv[1]
    new_password = sys.argv[2]

    password_hash = generate_password_hash(new_password)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE admins SET password_hash = %s WHERE username = %s",
            (password_hash, username)
        )
        if cursor.rowcount == 0:
            print(f"错误: 用户 '{username}' 不存在")
            sys.exit(1)
        print(f"用户 '{username}' 密码已重置")
    finally:
        conn.close()


if __name__ == '__main__':
    main()
