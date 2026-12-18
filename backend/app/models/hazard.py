# -*- coding: utf-8 -*-
"""
隐患 / 隐患处理记录 数据模型

隐患状态流转:
  上报(待审核) -> 审核通过(待整改) -> 分配整改(待整改) -> 开始整改(整改中)
  -> 提交整改(待验收) -> 验收通过(已完成)
  审核不通过 -> 已驳回
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Column, DateTime, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship

from app.database import Base

# SQLite 用 INTEGER 自增主键（唯一自增类型），MySQL 保持 BIGINT
PK = Integer().with_variant(BigInteger, "mysql")


class Hazard(Base):
    """隐患表"""
    __tablename__ = "hazard"

    id = Column(PK, primary_key=True, autoincrement=True, comment="隐患ID")
    hazard_no = Column(String(50), unique=True, nullable=False, comment="隐患编号")
    title = Column(String(200), nullable=False, comment="隐患标题")
    description = Column(Text, comment="隐患描述")
    hazard_type = Column(String(50), comment="隐患类型")
    risk_level = Column(String(20), default="一般", comment="风险等级: 重大/较大/一般/低")
    risk_point_id = Column(BigInteger, ForeignKey("risk_point.id"), comment="关联风险点ID")
    danger_source_id = Column(BigInteger, comment="关联危险源ID")
    images = Column(Text, comment="图片路径(JSON数组)")
    status = Column(String(20), default="待审核", comment="状态: 待审核/待整改/整改中/待验收/已完成/已驳回")
    source = Column(String(20), default="随手拍", comment="来源: 随手拍/巡检/AI识别/后台录入")
    report_user_id = Column(BigInteger, ForeignKey("sys_user.id"), nullable=False, comment="上报人ID")
    report_time = Column(DateTime, default=datetime.now, comment="上报时间")
    audit_user_id = Column(BigInteger, comment="审核人ID")
    audit_time = Column(DateTime, comment="审核时间")
    audit_remark = Column(String(255), comment="审核意见")
    rectify_user_id = Column(BigInteger, ForeignKey("sys_user.id"), comment="整改负责人ID")
    rectify_deadline = Column(DateTime, comment="整改期限")
    rectify_start_time = Column(DateTime, comment="整改开始时间")
    rectify_finish_time = Column(DateTime, comment="整改完成时间")
    rectify_measures = Column(Text, comment="整改措施")
    rectify_images = Column(Text, comment="整改照片(JSON数组)")
    verify_user_id = Column(BigInteger, ForeignKey("sys_user.id"), comment="验收人ID")
    verify_time = Column(DateTime, comment="验收时间")
    verify_remark = Column(String(255), comment="验收意见")
    ai_record_id = Column(BigInteger, comment="关联AI识别记录ID")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    # 关联查询（joined 方式避免 N+1）
    risk_point = relationship("RiskPoint", lazy="joined")
    reporter = relationship("User", lazy="joined", foreign_keys=[report_user_id])
    rectifier = relationship("User", lazy="joined", foreign_keys=[rectify_user_id], viewonly=True)
    verifier = relationship("User", lazy="joined", foreign_keys=[verify_user_id], viewonly=True)
    processes = relationship("HazardProcess", lazy="selectin", order_by="HazardProcess.id")

    # 状态流转规则
    STATUS_FLOW = {
        "待审核": ["待整改", "已驳回"],      # 审核通过 / 驳回
        "待整改": ["整改中"],                # 开始整改
        "整改中": ["待验收"],                # 提交整改
        "待验收": ["已完成", "整改中"],      # 验收通过 / 验收退回
        "已完成": [],
        "已驳回": [],
    }


class HazardProcess(Base):
    """隐患处理记录表"""
    __tablename__ = "hazard_process"

    id = Column(PK, primary_key=True, autoincrement=True, comment="记录ID")
    hazard_id = Column(BigInteger, ForeignKey("hazard.id"), nullable=False, comment="隐患ID")
    action = Column(String(20), comment="动作: 上报/审核/分配/整改/验收/驳回")
    user_id = Column(BigInteger, ForeignKey("sys_user.id"), comment="操作人ID")
    remark = Column(String(500), comment="处理说明")
    images = Column(Text, comment="图片(JSON数组)")
    created_at = Column(DateTime, default=datetime.now, comment="操作时间")

    user = relationship("User", lazy="joined")
