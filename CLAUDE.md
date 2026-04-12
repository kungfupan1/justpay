# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

多应用授权管理系统 (JustPay)，支持多个 App 共享一套授权管理后台。支持在线支付激活和离线注册码激活，使用 Ed25519 非对称签名。

## 构建与开发命令

### 后端
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env                                    # ADMIN_JWT_SECRET, ADMIN_SESSION_EXPIRE_HOURS, BASE_URL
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
docker-compose up --build    # backend:8001 + nginx:8083 (外部端口)
```

## 架构

### 后端 (backend/)

单 FastAPI 服务，SQLite 零配置存储。

```
backend/
├── main.py              # 入口: load .env → init_db → mount routers → CORS
├── database.py          # SQLite 建表 + get_db() (WAL mode, sqlite3.Row, foreign_keys=ON)
├── auth.py              # JWT (PyJWT HS256) + get_current_admin 依赖
├── payment/             # 支付适配器框架 (Adapter Pattern)
│   ├── base.py          #   PaymentAdapter ABC + CreateOrderResult/NotifyResult/OrderStatus
│   ├── wechat_native.py #   微信 Native Pay V3 (RSA-SHA256 签名, AES-256-GCM 回调解密)
│   └── __init__.py      #   _ADAPTERS 注册表 + get_adapter() 工厂函数
├── routers/
│   ├── public.py        # 客户端 API + 支付回调 + 订单同步
│   └── admin.py         # 管理 API (CRUD + keygen + 渠道管理)
├── crypto/              # Ed25519 签名/验签 + 机器码 (被 routers 使用)
├── shared/              # 旧版遗留模块 (PyMySQL 时期), 仅 scripts/generate_keys.py 引用 shared.crypto/
├── scripts/             # generate_keys.py, reset_admin_password.py
├── data/license.db      # SQLite 数据文件 (自动创建)
└── .env
```

### 支付适配器模式

添加新支付渠道：继承 `PaymentAdapter`，实现 `create_order`/`verify_notify`/`build_success_response`/`build_fail_response`，在 `payment/__init__.py` 的 `_ADAPTERS` 字典中注册。路由通过 `get_adapter(channel_type)` 获取实例，无需修改路由代码。

当前已注册：`wechat_pay` (微信 V3)。`alipay` 已在数据库种子数据中预置但尚未实现适配器。

### 路由结构

- `public_router` (无鉴权): `/api/*` 面向客户端, `/pay/notify/{channel_code}` 统一支付回调, `/api/order/sync` 主动查询补偿发卡
- `auth_router` (无鉴权): `/admin/login`, `/admin/profile`
- `admin_router` (需 JWT): `/admin/apps|plans|orders|channels|config|keygen/*`

关键端点：`/pay/notify/{channel_code}` 通过路径参数路由到对应适配器的 `verify_notify`，支持 V3 Header 签名验证。

### 前端 (adminweb/)

Vue 3 SPA，Element Plus UI (zh-CN)，Pinia 状态管理。

- `src/utils/request.ts` — Axios 封装：自动 Bearer token + 401 跳转 `/login`
- `src/router/index.ts` — 路由守卫检查 token，子路由：dashboard|apps|plans|orders|channels|keygen|config
- `src/views/Channels.vue` — 渠道配置编辑器：按 channel_type 动态生成配置表单，敏感字段自动脱敏显示

### 关键约定

- **API 响应格式**: 公开 API `{success, data, error}`, 管理 API `{code, data, message}`
- **注册码格式**: `REC-` + URL-safe Base64(版本1B=3 + 方案ID1B + CPU哈希8B + 到期时间戳4B_BE + Ed25519签名64B) = 78字节
- **机器码**: 16字符十六进制，显示格式 `XXXX-XXXX-XXXX-XXXX`，存储为去横线大写
- **密码**: werkzeug security，admin 首次登录时设置密码 (初始为空)
- **乐观锁发卡**: `_process_order_success()` 使用 `UPDATE ... WHERE status='pending'` 防止并发重复发卡
- **notify_url 自动生成**: 创建/更新渠道时，若 config 中 notify_url 为空，自动基于 BASE_URL 生成
- **所有价格、密钥、配置**从 `system_config` 表读取，不在代码中硬编码

### Crypto 模块同步

`backend/crypto/` 和 `backend/shared/crypto/` 内容重复。`routers/` 使用 `crypto/`，`scripts/` 使用 `shared.crypto/`。修改签名逻辑时需同步两处。

### 数据库核心表 (SQLite, database.py 自动创建)

`apps` (app_code 区分应用, payment_channel_id 绑定渠道), `payment_channels` (channel_type + config JSON), `license_plans` (关联 app_id), `orders` (source: payment/keygen, status: pending/paid/closed), `licenses`, `admins`, `system_config` (含 Ed25519 密钥对)

种子数据：预置 wechat/alipay 渠道、screen_recorder 应用、4 个方案 (single/monthly/yearly/permanent)。

## 技术栈

- **后端**: Python 3 + FastAPI + Uvicorn + SQLite (内置 sqlite3) + cryptography + PyJWT + werkzeug + httpx
- **前端**: Vue 3 + TypeScript + Vite + Element Plus + Vue Router + Pinia + Axios
