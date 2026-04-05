# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

多应用授权管理系统 (JustPay)，支持多个 App 共享一套授权管理后台。支持在线支付激活和离线注册码激活，使用 Ed25519 非对称签名。

## 项目结构

```
JustPay/
├── backend/                  # FastAPI + SQLite 单服务
│   ├── main.py               # 入口: uvicorn main:app --reload --port 8000
│   ├── database.py           # SQLite 初始化 + 连接管理
│   ├── auth.py               # JWT 认证 (PyJWT)
│   ├── routers/
│   │   ├── public.py         # 公开API (/api/*, /pay/*)
│   │   └── admin.py          # 管理API (/admin/*)
│   ├── crypto/               # Ed25519 签名/验签/机器码
│   ├── data/                 # SQLite 数据库文件 (license.db)
│   ├── scripts/              # 工具脚本
│   └── .env                  # 环境变量
└── adminweb/                 # Vue 3 管理后台前端
    └── src/
        ├── views/            # 页面 (Login, Dashboard, Apps, Plans, Orders, Channels, Keygen, Config)
        ├── router/           # Vue Router
        ├── stores/           # Pinia 状态
        └── utils/            # Axios 封装
```

## 构建与开发命令

### 后端 (一条命令启动)
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
python scripts/generate_keys.py            # 生成 Ed25519 密钥对
python scripts/reset_admin_password.py admin <password>
uvicorn main:app --reload --port 8000      # 启动全部 API + 自动建库建表
```

### 前端
```bash
cd adminweb
npm install
npm run dev       # :3000 (Vite 代理到 :8000)
npm run build     # 生产构建
```

## 关键架构决策

- **单服务**: FastAPI + SQLite，`uvicorn main:app --reload --port 8000` 一条命令搞定
- **SQLite**: 零配置，数据文件 `data/license.db`，首次启动自动建表
- **JWT 认证**: PyJWT + HS256，Bearer token in Authorization header
- **Ed25519 签名**: 注册码 = REC- + Base64(版本1B + 方案ID1B + CPU哈希8B + 时间戳4B + Ed25519签名64B) = 78字节
- **API 响应**: 公开API `{success, data, message}`，管理API `{code, data, message}`
- **反硬编码**: 所有价格、密钥、配置从数据库 system_config 表读取

## 数据库核心表 (SQLite, 自动创建)

- `apps` - 应用表 (app_code 区分不同应用)
- `payment_channels` - 支付渠道 (config JSON 存密钥)
- `license_plans` - 授权方案 (关联 app_id)
- `orders` - 订单 (source: payment/keygen)
- `licenses` - 激活码
- `admins` - 管理员
- `system_config` - 系统配置 (含 Ed25519 密钥对)

## 技术栈

- **后端**: Python 3 + FastAPI + Uvicorn + SQLite + cryptography + PyJWT
- **前端**: Vue 3 + TypeScript + Vite + Element Plus + Vue Router + Pinia + Axios
