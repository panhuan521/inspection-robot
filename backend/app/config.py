# -*- coding: utf-8 -*-
"""
巡检机器人 - 全局配置模块
通过环境变量可覆盖默认值，部署时可按需调整
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/ 目录


def _load_dotenv():
    """轻量加载 .env 文件（不引入额外依赖）"""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        os.environ.setdefault(key, value)


_load_dotenv()


def _env_bool(key: str, default: bool = False) -> bool:
    """读取布尔型环境变量（1/true/yes/on 视为真）"""
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


class Settings:
    """应用配置"""

    APP_NAME = "巡检机器人 - 隐患排查管理系统"
    API_PREFIX = "/api"

    # JWT 配置
    SECRET_KEY = os.getenv("SECRET_KEY", "your-jwt-secret-key-here")
    ALGORITHM = "HS256"
    # Token 有效期（分钟），默认 7 天
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60 * 24 * 7))

    # MySQL 数据库连接
    # 格式: mysql+pymysql://用户:密码@主机:端口/库名?charset=utf8mb4
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:123456@127.0.0.1:3306/hazard_inspection?charset=utf8mb4",
    )

    # 文件存储配置（本地存储，返回可访问 URL）
    UPLOAD_DIR = BASE_DIR / "uploads"
    STATIC_URL = "/static"
    MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 单文件最大 10MB

    # AI 识别服务配置
    # AI_PROVIDER: mock=内置模拟引擎(无需外部服务,开箱即用) / http=对接外部HTTP接口 / glm=智谱GLM视觉大模型
    AI_PROVIDER = os.getenv("AI_PROVIDER", "mock")
    AI_HTTP_URL = os.getenv("AI_HTTP_URL", "")          # 外部识别接口地址
    AI_HTTP_TOKEN = os.getenv("AI_HTTP_TOKEN", "")      # 外部接口鉴权Token

    # 智谱 GLM 视觉大模型配置
    GLM_API_KEY = os.getenv("GLM_API_KEY", "")          # 智谱开放平台 API Key
    GLM_API_URL = os.getenv("GLM_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")
    GLM_MODEL = os.getenv("GLM_MODEL", "glm-4v-flash")  # 免费视觉模型

    # 微信小程序登录配置
    # 配齐 APPID + SECRET 后走真实 jscode2session；两者缺一时，仅当 WECHAT_MOCK_LOGIN=true
    # 才允许用 code 派生模拟 openid（只供本地联调，生产环境必须保持 false）
    WECHAT_APPID = os.getenv("WECHAT_APPID", "")
    WECHAT_SECRET = os.getenv("WECHAT_SECRET", "")
    WECHAT_MOCK_LOGIN = _env_bool("WECHAT_MOCK_LOGIN", False)
    WECHAT_CODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"

    # 启动时自动建表并补齐基础种子数据（角色/部门/账号/字典）
    # 库中已有数据时不会覆盖；生产环境如希望完全由 init.sql 掌控可置为 false
    INIT_DB_ON_STARTUP = _env_bool("INIT_DB_ON_STARTUP", True)


settings = Settings()
