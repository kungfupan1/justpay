# JustPay 客户端接入文档

## 概述

JustPay 提供一组公开 API，供第三方应用（客户端）接入授权购买和验证流程。无需鉴权，直接调用。

**Base URL**: `https://payment.winepipeline.com`

**协议**: HTTPS + JSON

---

## 接入流程

```
客户端启动 → 获取方案列表(1) → 用户选择方案 → 创建订单(2) → 弹出支付二维码/链接
     ↑                                                              ↓
     ↓                                                    用户扫码支付
     ← 轮询订单状态(3) ← ← ← ← ← ← ← ← ← ← ← ← ← ← ← ← ← ←
     ↓
   支付成功 → 拿到 license_code → 本地保存 → 验证授权(4)
```

---

## 接口列表

### 1. 获取方案列表

获取指定应用的可用授权方案（套餐）和用于验签的公钥。

```
GET /api/plans?app_code={app_code}
```

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| app_code | string | 是 | 应用编码，由管理后台分配 |

**响应**:

```json
{
  "success": true,
  "data": {
    "plans": [
      {
        "id": 1,
        "plan_code": "monthly",
        "plan_name": "月度授权包",
        "price": 5.99,
        "duration_days": 30,
        "sort_order": 2
      }
    ],
    "public_key": "MCowBQYDK2VwAy...（Ed25519 公钥 Base64）"
  }
}
```

> `public_key` 仅需首次获取并本地缓存，用于后续离线验证授权码。

---

### 2. 创建订单

用户选择方案后，调用此接口创建支付订单。

```
POST /api/order/create
Content-Type: application/json
```

**请求体**:

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| app_code | string | 是 | 应用编码 |
| plan_id | int | 是 | 方案 ID，从「获取方案列表」接口获得 |
| machine_code | string | 是 | 客户端机器码（见下方格式说明） |

**请求示例**:

```json
{
  "app_code": "screen_recorder",
  "plan_id": 2,
  "machine_code": "ABCD-1234-EFGH-5678"
}
```

**响应**:

```json
{
  "success": true,
  "data": {
    "order_no": "20260405143022123456",
    "payment_channel": "wechat",
    "code_url": "weixin://wxpay/bizpayurl?pr=xxx",
    "amount": 5.99
  }
}
```

| 字段 | 说明 |
|------|------|
| order_no | 订单号，用于后续查询 |
| payment_channel | 支付方式标识 |
| code_url | 支付链接/二维码内容，客户端据此生成二维码或跳转 |
| amount | 应付金额（元） |

---

### 3. 查询订单状态

创建订单后轮询此接口，检测是否支付成功。

```
GET /api/order/check?order_no={order_no}
```

**参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| order_no | string | 是 | 创建订单返回的订单号 |

**响应（未支付）**:

```json
{
  "success": true,
  "data": {
    "order_no": "20260405143022123456",
    "status": "pending",
    "amount": 5.99
  }
}
```

**响应（已支付）**:

```json
{
  "success": true,
  "data": {
    "order_no": "20260405143022123456",
    "status": "paid",
    "amount": 5.99,
    "license_code": "REC-VOFXaVIB...（完整授权码）",
    "expire_date": "2026-05-05"
  }
}
```

> 轮询建议：每 3 秒查询一次，最长轮询 5 分钟。支付成功后立即停止。

---

### 4. 验证授权码

验证授权码的合法性、有效期等信息。支持在线和离线两种方式。

#### 4.1 在线验证

```
POST /api/license/verify
Content-Type: application/json
```

**请求体**:

```json
{
  "license_code": "REC-VOFXaVIB..."
}
```

**响应**:

```json
{
  "success": true,
  "data": {
    "valid": true,
    "plan_id": 2,
    "expire_date": "2026-05-05",
    "machine_code": "ABCD1234EFGH5678",
    "expired": false
  }
}
```

#### 4.2 离线验证（推荐）

客户端本地使用公钥验证，无需网络请求。流程：

1. 首次联网时调用「获取方案列表」拿到 `public_key` 并本地持久化
2. 收到 `license_code` 后，本地使用 Ed25519 公钥验签
3. 验证通过后解析出 `plan_id`、`expire_date`、`machine_code`
4. 核对 `machine_code` 是否匹配本机，`expire_date` 是否未过期

**授权码结构**:

```
REC-{Base64URL 编码的二进制数据}

二进制数据（78 字节）:
  字节 0:    版本号（当前为 3）
  字节 1:    方案 ID
  字节 2-9:  机器码哈希（8 字节）
  字节 10-13: 到期时间戳（大端序 uint32）
  字节 14-77: Ed25519 签名（64 字节）
```

---

## 错误响应

所有接口错误时返回统一格式：

```json
{
  "success": false,
  "error": "错误描述文字"
}
```

| 场景 | error 信息 |
|------|-----------|
| app_code 不存在 | 应用不存在 |
| plan_id 无效 | 方案不存在 |
| order_no 不存在 | 订单不存在 |
| 系统未配置公钥 | 系统未配置公钥 |
| license_code 无效 | 签名验证失败 |

---

## 机器码格式

客户端生成的机器码用于绑定授权到特定设备。

- **格式**: `XXXX-XXXX-XXXX-XXXX`（16 位十六进制，4 组，`-` 分隔）
- **示例**: `ABCD-1234-EFGH-5678`
- **要求**: 仅含 `0-9`、`A-F`，不区分大小写，服务端会自动转大写去 `-`
- **生成建议**: 取 CPU ID、硬盘序列号、MAC 地址等硬件信息的 SHA256 哈希前 16 字符

---

## 接入 Checklist

- [ ] 获取 `app_code`（管理后台创建应用时分配）
- [ ] 实现「获取方案列表」→ 展示可选套餐
- [ ] 实现「创建订单」→ 展示支付二维码
- [ ] 实现「轮询订单状态」→ 检测支付结果
- [ ] 收到 `license_code` 后本地持久化保存
- [ ] 实现本地 Ed25519 离线验签（使用缓存的 `public_key`）
- [ ] 每次启动时验证授权码有效性 + 过期时间
