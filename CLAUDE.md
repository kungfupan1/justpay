# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

多应用授权管理系统 (JustPay)，支持多个 App 共享一套授权管理后台。支持在线支付激活和离线注册码激活，使用 Ed25519 非对称签名。

## 构建与开发命令

### 后端
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env                                    # ADMIN_JWT_SECRET, BASE_URL
python scripts/generate_keys.py                         # 生成 Ed25519 密钥对，手动填入 system_config 表
python scripts/reset_admin_password.py admin <password>
uvicorn main:app --reload --port 8000                   # 启动 API + 自动建库建表
```

### 前端
```bash
cd adminweb
npm install
npm run dev       # :3000 (Vite 代理 /admin /api /pay → :8000)
npm run build     # 生产构建
```

### Docker
```bash
docker-compose up --build    # backend:8000 + adminweb:80 (nginx)
```

## 架构

### 后端 (backend/)

单 FastAPI 服务，SQLite 零配置存储。

```
backend/
├── main.py              # 入口: load .env → init_db → mount routers
├── database.py          # SQLite 建表 + get_db() 上下文管理器 (WAL mode, sqlite3.Row)
├── auth.py              # JWT (PyJWT HS256) 生成 + get_current_admin 依赖
├── routers/
│   ├── public.py        # 客户端 API — /api/plans, /api/order/*, /api/license/verify, /pay/notify
│   └── admin.py         # 管理 API — /admin/apps, plans, orders, channels, config, keygen + /admin/login
├── crypto/              # 当前使用的 Ed25519 模块 (被 routers 直接 import)
├── shared/              # 旧版模块 (PyMySQL DB), 仍被 scripts/generate_keys.py 引用
├── scripts/             # generate_keys.py, reset_admin_password.py
├── data/license.db      # SQLite 数据文件 (自动创建)
└── .env
```

**路由结构:**
- `public_router` (无鉴权): `/api/*` 面向客户端, `/pay/*` 支付回调
- `auth_router` (无鉴权): `/admin/login`, `/admin/profile`
- `admin_router` (需 JWT): `/admin/apps|plans|orders|channels|config|keygen/*`

### 前端 (adminweb/)

Vue 3 SPA，Element Plus UI，Axios 封装 (自动 Bearer token + 401 跳转)。

路由: `/login` → `/dashboard|apps|plans|orders|channels|keygen|config`

### 关键约定

- **API 响应格式**: 公开 API `{success, data, error}`, 管理 API `{code, data, message}`
- **注册码格式**: `REC-` + URL-safe Base64(版本1B + 方案ID1B + CPU哈希8B + 到期时间戳4B + Ed25519签名64B) = 78字节
- **机器码**: 16字符十六进制，显示格式 `XXXX-XXXX-XXXX-XXXX`，存储为去横线大写
- **密码**: werkzeug security (generate/check password_hash)，admin 首次登录时自动设置密码
- **所有价格、密钥、配置**从 `system_config` 表读取，不在代码中硬编码
- **支付回调**: `/pay/notify` (微信) 和 `/pay/notify/alipay` 目前是 stub (TODO)

### Crypto 模块说明

`backend/crypto/` 和 `backend/shared/crypto/` 内容重复。`routers/` 使用 `crypto/`，`scripts/` 使用 `shared.crypto/`。修改签名逻辑时需同步两处。

### 数据库核心表 (SQLite, database.py 自动创建)

`apps` (app_code 区分应用), `payment_channels` (config JSON), `license_plans` (关联 app_id), `orders` (source: payment/keygen), `licenses`, `admins`, `system_config` (含 Ed25519 密钥对)

## 技术栈

- **后端**: Python 3 + FastAPI + Uvicorn + SQLite (内置 sqlite3) + cryptography + PyJWT + werkzeug
- **前端**: Vue 3 + TypeScript + Vite + Element Plus + Vue Router + Pinia + Axios
