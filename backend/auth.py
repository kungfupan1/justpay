"""
JWT 认证工具
"""

import os
from pathlib import Path
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Request, HTTPException
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

JWT_SECRET = os.getenv("ADMIN_JWT_SECRET", "change-this-secret")
SESSION_HOURS = int(os.getenv("ADMIN_SESSION_EXPIRE_HOURS", "24"))


def generate_token(admin_id: int, username: str, role: str) -> str:
    payload = {
        "admin_id": admin_id,
        "username": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


async def get_current_admin(request: Request) -> dict:
    """FastAPI 依赖：从 Authorization header 提取并验证 JWT"""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")

    token = auth[7:]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return {
            "admin_id": payload["admin_id"],
            "username": payload["username"],
            "role": payload["role"],
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="登录已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="无效的令牌")
