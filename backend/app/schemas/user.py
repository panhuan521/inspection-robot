# -*- coding: utf-8 -*-
"""
用户 / 部门 / 角色 Schema
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    parent_id: int = 0
    leader: Optional[str] = None
    phone: Optional[str] = None
    remark: Optional[str] = None
    status: int = 1


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: int = 0
    leader: Optional[str] = None
    phone: Optional[str] = None
    remark: Optional[str] = None


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    description: Optional[str] = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    real_name: Optional[str] = None
    mobile: Optional[str] = None
    avatar: Optional[str] = None
    department_id: Optional[int] = None
    role_id: Optional[int] = None
    status: int = 1
    openid: Optional[str] = None
    last_login_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    department: Optional[DepartmentOut] = None
    role: Optional[RoleOut] = None


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=6, max_length=64)
    real_name: Optional[str] = None
    mobile: Optional[str] = None
    department_id: Optional[int] = None
    role_id: Optional[int] = None


class UserUpdate(BaseModel):
    real_name: Optional[str] = None
    mobile: Optional[str] = None
    department_id: Optional[int] = None
    role_id: Optional[int] = None
    status: Optional[int] = None


class UserProfileUpdate(BaseModel):
    """个人资料修改"""
    real_name: Optional[str] = None
    mobile: Optional[str] = None
    avatar: Optional[str] = None


class ChangePassword(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)


class LoginIn(BaseModel):
    username: str
    password: str


class WechatLoginIn(BaseModel):
    """微信小程序登录: 前端 wx.login() 拿到 code 后提交。
    openid 一律由服务端向微信换取，不接受客户端传入，防止伪造他人身份。"""
    code: str = Field(min_length=1, max_length=128)


class LoginOut(BaseModel):
    token: str
    user: UserOut
