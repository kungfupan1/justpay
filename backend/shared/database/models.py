"""
数据库连接管理模块

使用 PyMySQL 直接连接，支持从环境变量读取配置。
"""

import os
import pymysql
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '..', '.env'))


def get_connection():
    """获取数据库连接"""
    conn = pymysql.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 3306)),
        user=os.getenv('DB_USER', 'root'),
        password=os.getenv('DB_PASSWORD', ''),
        database=os.getenv('DB_NAME', 'license_system'),
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True
    )
    return conn


def init_db_pool():
    """初始化数据库连接（验证连接可用性）"""
    conn = get_connection()
    conn.close()
