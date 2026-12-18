# -*- coding: utf-8 -*-
"""
巡检机器人 - 数据库连接模块
基于 SQLAlchemy 2.0，提供同步会话
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """所有 ORM 模型的基类"""
    pass


# 创建数据库引擎：池预检 + 周期性回收，避免 MySQL 8h 空闲断连
engine_kwargs = {"pool_pre_ping": True, "echo": False}
if not settings.DATABASE_URL.startswith("sqlite"):
    # MySQL 连接池参数（SQLite 不支持）
    engine_kwargs.update(pool_recycle=3600, pool_size=10, max_overflow=20)
engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

# 会话工厂
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db():
    """FastAPI 依赖：提供数据库会话，请求结束后自动关闭"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """根据 ORM 模型创建所有表（增量，不覆盖已有数据）"""
    from app import models  # noqa: F401  确保模型全部注册

    Base.metadata.create_all(bind=engine)
