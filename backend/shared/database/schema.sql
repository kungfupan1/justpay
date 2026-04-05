-- ============================================================
-- 文件: shared/database/schema.sql
-- 多App授权管理系统 - 数据库建表脚本
-- ============================================================

CREATE DATABASE IF NOT EXISTS license_system DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE license_system;

-- ========== 应用表 ==========
CREATE TABLE apps (
    id INT PRIMARY KEY AUTO_INCREMENT,
    app_code VARCHAR(32) UNIQUE NOT NULL COMMENT '应用代码',
    app_name VARCHAR(64) NOT NULL COMMENT '应用名称',
    description VARCHAR(256),
    payment_channel_id INT DEFAULT NULL COMMENT '默认支付渠道ID',
    is_active BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) COMMENT '应用表';

-- ========== 支付渠道表 ==========
CREATE TABLE payment_channels (
    id INT PRIMARY KEY AUTO_INCREMENT,
    channel_code VARCHAR(32) UNIQUE NOT NULL COMMENT '渠道代码(wechat/alipay等)',
    channel_name VARCHAR(64) NOT NULL COMMENT '渠道名称',
    channel_type VARCHAR(32) NOT NULL COMMENT '渠道类型(wechat_pay/alipay等)',
    config JSON NOT NULL COMMENT '渠道配置(密钥等，按渠道类型不同)',
    is_active BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) COMMENT '支付渠道表';

-- ========== 授权方案表 ==========
CREATE TABLE license_plans (
    id INT PRIMARY KEY AUTO_INCREMENT,
    app_id INT NOT NULL,
    plan_code VARCHAR(32) NOT NULL COMMENT '方案代码',
    plan_name VARCHAR(64) NOT NULL COMMENT '方案名称',
    price DECIMAL(10, 2) NOT NULL COMMENT '价格（元）',
    duration_days INT NOT NULL COMMENT '有效期天数',
    sort_order INT DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_app_plan (app_id, plan_code)
) COMMENT '授权方案表';

-- ========== 订单表 ==========
CREATE TABLE orders (
    id INT PRIMARY KEY AUTO_INCREMENT,
    order_no VARCHAR(64) UNIQUE NOT NULL,
    app_id INT NOT NULL,
    plan_id INT NOT NULL,
    cpu_id VARCHAR(64) COMMENT '用户机器码',
    amount DECIMAL(10, 2) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' COMMENT 'pending/paid/closed',
    payment_channel VARCHAR(32) COMMENT '支付渠道代码(wechat/alipay等)',
    transaction_id VARCHAR(64) COMMENT '第三方交易号',
    license_code VARCHAR(256) COMMENT '生成的注册码',
    expire_date DATE,
    source VARCHAR(20) DEFAULT 'payment' COMMENT 'payment/keygen',
    paid_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_order_no (order_no)
) COMMENT '订单表';

-- ========== 激活码表 ==========
CREATE TABLE licenses (
    id INT PRIMARY KEY AUTO_INCREMENT,
    app_id INT NOT NULL,
    license_code VARCHAR(256) UNIQUE NOT NULL COMMENT '注册码',
    cpu_id VARCHAR(64) COMMENT '绑定的机器码',
    plan_id INT NOT NULL,
    order_id INT,
    expire_date DATE NOT NULL,
    source VARCHAR(20) DEFAULT 'payment',
    is_revoked BOOLEAN DEFAULT FALSE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_license_code (license_code),
    INDEX idx_cpu_id (cpu_id)
) COMMENT '激活码表';

-- ========== 管理员表 ==========
CREATE TABLE admins (
    id INT PRIMARY KEY AUTO_INCREMENT,
    username VARCHAR(32) UNIQUE NOT NULL,
    password_hash VARCHAR(128) NOT NULL,
    role VARCHAR(20) DEFAULT 'admin',
    last_login_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) COMMENT '管理员表';

-- ========== 系统配置表 ==========
CREATE TABLE system_config (
    id INT PRIMARY KEY AUTO_INCREMENT,
    config_key VARCHAR(64) UNIQUE NOT NULL,
    config_value TEXT,
    description VARCHAR(256),
    is_secret BOOLEAN DEFAULT FALSE,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) COMMENT '系统配置表';
