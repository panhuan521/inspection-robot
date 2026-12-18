# -*- coding: utf-8 -*-
"""
用户/部门/角色 数据模型
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, String, Text,
)

# SQLite 用 INTEGER 自增主键（唯一自增类型），MySQL 保持 BIGINT
PK = Integer().with_variant(BigInteger, "mysql")
from sqlalchemy.orm import relationship

from app.database import Base


class Department(Base):
    """部门表"""
    __tablename__ = "sys_department"

    id = Column(PK, primary_key=True, autoincrement=True, comment="部门ID")
    name = Column(String(100), nullable=False, comment="部门名称")
    parent_id = Column(BigInteger, default=0, comment="上级部门ID,0为顶级")
    leader = Column(String(50), comment="部门负责人")
    phone = Column(String(20), comment="联系电话")
    remark = Column(String(255), comment="备注")
    status = Column(Integer, default=1, comment="状态 1启用 0停用")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")


class Role(Base):
    """角色表"""
    __tablename__ = "sys_role"

    id = Column(PK, primary_key=True, autoincrement=True, comment="角色ID")
    code = Column(String(50), unique=True, nullable=False, comment="角色编码")
    name = Column(String(50), nullable=False, comment="角色名称")
    description = Column(String(255), comment="角色描述")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")


class User(Base):
    """用户表"""
    __tablename__ = "sys_user"

    id = Column(PK, primary_key=True, autoincrement=True, comment="用户ID")
    username = Column(String(50), unique=True, nullable=False, comment="登录账号")
    password_hash = Column(String(255), nullable=False, comment="密码哈希(bcrypt)")
    real_name = Column(String(50), comment="姓名")
    mobile = Column(String(20), comment="手机号")
    avatar = Column(String(255), comment="头像URL")
    department_id = Column(BigInteger, ForeignKey("sys_department.id"), comment="所属部门ID")
    role_id = Column(BigInteger, ForeignKey("sys_role.id"), comment="角色ID")
    openid = Column(String(64), comment="微信openid")
    status = Column(Integer, default=1, comment="状态 1启用 0禁用")
    last_login_at = Column(DateTime, comment="最后登录时间")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    department = relationship("Department", lazy="joined")
    role = relationship("Role", lazy="joined")
