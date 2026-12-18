# -*- coding: utf-8 -*-
"""
AI识别记录 / 系统字典 / 标化文档 / 操作日志 数据模型
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Column, DateTime, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship

from app.database import Base

# SQLite 用 INTEGER 自增主键（唯一自增类型），MySQL 保持 BIGINT
PK = Integer().with_variant(BigInteger, "mysql")


class AIRecord(Base):
    """AI识别记录表"""
    __tablename__ = "ai_record"

    id = Column(PK, primary_key=True, autoincrement=True, comment="记录ID")
    image_path = Column(String(255), nullable=False, comment="识别图片路径")
    hazard_type = Column(String(50), comment="识别隐患类别")
    risk_level = Column(String(20), comment="风险等级")
    description = Column(Text, comment="隐患描述")
    suggestion = Column(Text, comment="整改建议")
    confidence = Column(Integer, comment="识别置信度(0-100)")
    result_json = Column(Text, comment="原始识别结果JSON")
    source = Column(String(20), default="AI识别", comment="来源")
    status = Column(String(20), default="待处理", comment="状态: 待处理/已转为隐患/已忽略")
    user_id = Column(BigInteger, ForeignKey("sys_user.id"), comment="识别用户ID")
    hazard_id = Column(BigInteger, comment="转为隐患后的隐患ID")
    created_at = Column(DateTime, default=datetime.now, comment="识别时间")

    user = relationship("User", lazy="joined")


class SysDict(Base):
    """数据字典表"""
    __tablename__ = "sys_dict"

    id = Column(PK, primary_key=True, autoincrement=True, comment="字典ID")
    dict_type = Column(String(50), nullable=False, comment="字典类型编码")
    dict_label = Column(String(50), nullable=False, comment="字典标签(显示名)")
    dict_value = Column(String(50), nullable=False, comment="字典值")
    sort = Column(Integer, default=0, comment="排序")
    status = Column(Integer, default=1, comment="状态 1启用 0停用")
    remark = Column(String(255), comment="备注")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")


class SysDoc(Base):
    """标化建设文档表"""
    __tablename__ = "sys_doc"

    id = Column(PK, primary_key=True, autoincrement=True, comment="文档ID")
    title = Column(String(200), nullable=False, comment="文档标题")
    category = Column(String(50), comment="分类: 安全制度/规范文件/检查标准/应急预案")
    file_path = Column(String(255), nullable=False, comment="文件存储路径")
    file_name = Column(String(255), comment="原始文件名")
    file_size = Column(BigInteger, default=0, comment="文件大小(字节)")
    file_type = Column(String(20), comment="文件类型")
    publisher_id = Column(BigInteger, comment="上传人ID")
    download_count = Column(Integer, default=0, comment="下载次数")
    status = Column(Integer, default=1, comment="状态 1上架 0下架")
    created_at = Column(DateTime, default=datetime.now, comment="上传时间")


class Feedback(Base):
    """意见反馈表"""
    __tablename__ = "sys_feedback"

    id = Column(PK, primary_key=True, autoincrement=True, comment="反馈ID")
    user_id = Column(BigInteger, comment="反馈用户ID")
    content = Column(Text, nullable=False, comment="反馈内容")
    contact = Column(String(50), comment="联系方式")
    status = Column(Integer, default=0, comment="状态 0待处理 1已处理")
    created_at = Column(DateTime, default=datetime.now, comment="反馈时间")


class OperationLog(Base):
    """操作日志表"""
    __tablename__ = "sys_operation_log"

    id = Column(PK, primary_key=True, autoincrement=True, comment="日志ID")
    user_id = Column(BigInteger, comment="操作用户ID")
    username = Column(String(50), comment="操作用户名")
    module = Column(String(50), comment="操作模块")
    action = Column(String(100), comment="操作动作")
    method = Column(String(10), comment="请求方法")
    url = Column(String(255), comment="请求URL")
    ip = Column(String(50), comment="请求IP")
    params = Column(Text, comment="请求参数")
    status = Column(Integer, default=1, comment="状态 1成功 0失败")
    cost_ms = Column(Integer, comment="耗时(毫秒)")
    created_at = Column(DateTime, default=datetime.now, comment="操作时间")
