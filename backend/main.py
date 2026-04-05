"""
JustPay 后端 - 单服务入口

启动: uvicorn main:app --reload --port 8000
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# 加载 .env
load_dotenv(Path(__file__).parent / ".env")

from database import init_db
from routers.public import router as public_router
from routers.admin import router as admin_router, auth_router

init_db()

app = FastAPI(title="JustPay API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 公开 API (面向客户端)
app.include_router(public_router)

# 管理后台 API
app.include_router(auth_router)   # 登录/个人信息 (无需鉴权)
app.include_router(admin_router)  # 管理操作 (需要鉴权)


@app.get("/")
def root():
    return {"service": "JustPay API", "status": "running"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", reload=True, port=8000)
