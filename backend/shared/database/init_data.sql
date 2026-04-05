-- ============================================================
-- 文件: shared/database/init_data.sql
-- 初始化数据
-- ============================================================

USE license_system;

-- 插入支付渠道
INSERT INTO payment_channels (channel_code, channel_name, channel_type, config) VALUES
('wechat', '微信支付', 'wechat_pay', '{"mch_id": "", "api_v2_key": "", "notify_url": ""}'),
('alipay', '支付宝', 'alipay', '{"app_id": "", "private_key": "", "notify_url": ""}');

-- 插入录屏王应用（关联微信支付渠道）
INSERT INTO apps (app_code, app_name, description, payment_channel_id) VALUES
('screen_recorder', '录屏王', 'Windows屏幕录制软件', 1);

-- 插入授权方案
INSERT INTO license_plans (app_id, plan_code, plan_name, price, duration_days, sort_order) VALUES
(1, 'single', '单日通行证', 1.99, 1, 1),
(1, 'monthly', '月度授权包', 5.99, 30, 2),
(1, 'yearly', '年度授权包', 19.90, 365, 3),
(1, 'permanent', '永久买断', 39.90, 9999, 4);

-- 插入系统配置
INSERT INTO system_config (config_key, config_value, description, is_secret) VALUES
('license_private_key', '', 'Ed25519私钥(Base64) - 仅服务端使用', TRUE),
('license_public_key', '', 'Ed25519公钥(Base64) - 硬编码到客户端', FALSE);

-- 插入默认管理员（密码需要通过 scripts/reset_admin_password.py 设置）
INSERT INTO admins (username, password_hash, role) VALUES
('admin', '', 'super_admin');
