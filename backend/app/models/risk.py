# -*- coding: utf-8 -*-
"""
风险点 / 危险源 数据模型
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Column, DateTime, ForeignKey, Integer, Numeric, String, Text,
)
from sqlalchemy.orm import relationship

from app.database import Base

# SQLite 用 INTEGER 自增主键（唯一自增类型），MySQL 保持 BIGINT
PK = Integer().with_variant(BigInteger, "mysql")


class RiskPoint(Base):
    """风险点表"""
    __tablename__ = "risk_point"

    id = Column(PK, primary_key=True, autoincrement=True, comment="风险点ID")
    code = Column(String(50), unique=True, nullable=False, comment="风险点编码")
    name = Column(String(100), nullable=False, comment="风险点名称")
    location = Column(String(255), comment="具体位置")
    category = Column(String(50), comment="风险点类别")
    risk_level = Column(String(20), default="黄", comment="风险等级: 红/橙/黄/蓝")
    latitude = Column(Numeric(10, 6), comment="纬度")
    longitude = Column(Numeric(10, 6), comment="经度")
    qr_content = Column(String(255), comment="二维码内容(扫码唯一标识)")
    qr_code = Column(String(255), comment="二维码图片路径")
    department_id = Column(BigInteger, ForeignKey("sys_department.id"), comment="责任部门ID")
    manager = Column(String(50), comment="责任人")
    description = Column(Text, comment="风险点描述")
    status = Column(Integer, default=1, comment="状态 1启用 0停用")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    department = relationship("Department", lazy="joined")
    danger_sources = relationship("DangerSource", lazy="selectin")


class DangerSource(Base):
    """危险源表"""
    __tablename__ = "danger_source"

    id = Column(PK, primary_key=True, autoincrement=True, comment="危险源ID")
    risk_point_id = Column(BigInteger, ForeignKey("risk_point.id"), nullable=False, comment="所属风险点ID")
    name = Column(String(100), nullable=False, comment="危险源名称")
    source_type = Column(String(50), comment="危险源类型")
    risk_level = Column(String(20), default="黄", comment="风险等级: 红/橙/黄/蓝")
    description = Column(Text, comment="危险源描述")
    control_measures = Column(Text, comment="管控措施")
    status = Column(Integer, default=1, comment="状态 1启用 0停用")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
