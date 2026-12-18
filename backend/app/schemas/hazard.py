# -*- coding: utf-8 -*-
"""
隐患 / 隐患处理记录 Schema
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.risk import RiskPointBrief
from app.schemas.user import UserOut


class HazardProcessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    hazard_id: int
    action: Optional[str] = None
    user_id: Optional[int] = None
    remark: Optional[str] = None
    images: Optional[str] = None
    created_at: Optional[datetime] = None
    user: Optional[UserOut] = None


class HazardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    hazard_no: str
    title: str
    description: Optional[str] = None
    hazard_type: Optional[str] = None
    risk_level: str = "一般"
    risk_point_id: Optional[int] = None
    danger_source_id: Optional[int] = None
    images: Optional[str] = None
    status: str
    source: Optional[str] = None
    report_user_id: int
    report_time: Optional[datetime] = None
    audit_remark: Optional[str] = None
    rectify_user_id: Optional[int] = None
    rectify_deadline: Optional[datetime] = None
    rectify_start_time: Optional[datetime] = None
    rectify_finish_time: Optional[datetime] = None
    rectify_measures: Optional[str] = None
    rectify_images: Optional[str] = None
    verify_remark: Optional[str] = None
    ai_record_id: Optional[int] = None
    created_at: Optional[datetime] = None
    risk_point: Optional[RiskPointBrief] = None
    reporter: Optional[UserOut] = None
    rectifier: Optional[UserOut] = None
    verifier: Optional[UserOut] = None
    processes: List[HazardProcessOut] = []


class HazardCreate(BaseModel):
    """隐患上报（小程序/后台通用）"""
    title: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    hazard_type: Optional[str] = None
    risk_level: Optional[str] = "一般"
    risk_point_id: Optional[int] = None
    danger_source_id: Optional[int] = None
    images: Optional[List[str]] = None          # 图片URL数组
    source: str = "随手拍"
    ai_record_id: Optional[int] = None           # 从AI识别结果一键转上报


class HazardAudit(BaseModel):
    """审核隐患"""
    passed: bool = True
    remark: Optional[str] = None
    risk_level: Optional[str] = None             # 审核时可修正风险等级


class HazardAssign(BaseModel):
    """分配整改"""
    rectify_user_id: int
    rectify_deadline: Optional[datetime] = None
    remark: Optional[str] = None


class HazardRectifyStart(BaseModel):
    """开始整改"""
    remark: Optional[str] = None


class HazardRectifyFinish(BaseModel):
    """提交整改完成"""
    measures: str = Field(min_length=1, max_length=1000)
    images: Optional[List[str]] = None
    remark: Optional[str] = None


class HazardVerify(BaseModel):
    """验收销号"""
    passed: bool = True
    remark: Optional[str] = None
