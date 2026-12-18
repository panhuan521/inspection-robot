# -*- coding: utf-8 -*-
"""
巡检任务 / 巡检记录 数据模型
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Column, DateTime, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship

from app.database import Base

# SQLite 用 INTEGER 自增主键（唯一自增类型），MySQL 保持 BIGINT
PK = Integer().with_variant(BigInteger, "mysql")


class InspectionTask(Base):
    """巡检任务表"""
    __tablename__ = "inspection_task"

    id = Column(PK, primary_key=True, autoincrement=True, comment="任务ID")
    task_no = Column(String(50), unique=True, nullable=False, comment="任务编号")
    title = Column(String(200), nullable=False, comment="任务名称")
    risk_point_id = Column(BigInteger, ForeignKey("risk_point.id"), comment="巡检风险点ID")
    frequency = Column(String(20), default="每周", comment="巡检频次: 每日/每周/每月")
    assignee_id = Column(BigInteger, ForeignKey("sys_user.id"), comment="巡检人ID")
    plan_time = Column(DateTime, comment="计划巡检时间")
    deadline = Column(DateTime, comment="截止时间")
    status = Column(String(20), default="待巡检", comment="状态: 待巡检/已巡检/超期")
    remark = Column(String(255), comment="备注")
    created_by = Column(BigInteger, comment="创建人ID")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    risk_point = relationship("RiskPoint", lazy="joined")
    assignee = relationship("User", lazy="joined")


class InspectionRecord(Base):
    """巡检记录表"""
    __tablename__ = "inspection_record"

    id = Column(PK, primary_key=True, autoincrement=True, comment="记录ID")
    task_id = Column(BigInteger, ForeignKey("inspection_task.id"), comment="关联巡检任务ID(可为空)")
    risk_point_id = Column(BigInteger, ForeignKey("risk_point.id"), nullable=False, comment="巡检风险点ID")
    inspector_id = Column(BigInteger, ForeignKey("sys_user.id"), nullable=False, comment="巡检人ID")
    inspect_time = Column(DateTime, default=datetime.now, comment="巡检时间")
    check_result = Column(String(20), default="正常", comment="巡检结果: 正常/异常/存在隐患")
    description = Column(Text, comment="现场备注")
    images = Column(Text, comment="现场照片(JSON数组)")
    qr_content = Column(String(255), comment="扫码内容")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    risk_point = relationship("RiskPoint", lazy="joined")
    inspector = relationship("User", lazy="joined")
    task = relationship("InspectionTask", lazy="joined")
