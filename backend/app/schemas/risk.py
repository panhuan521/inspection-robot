# -*- coding: utf-8 -*-
"""
风险点 / 危险源 Schema
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import DepartmentOut


class RiskPointBrief(BaseModel):
    """风险点简要信息（嵌套于其他模型）"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    location: Optional[str] = None
    risk_level: str = "黄"


class DangerSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    risk_point_id: int
    name: str
    source_type: Optional[str] = None
    risk_level: str = "黄"
    description: Optional[str] = None
    control_measures: Optional[str] = None
    status: int = 1


class RiskPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    location: Optional[str] = None
    category: Optional[str] = None
    risk_level: str = "黄"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    qr_content: Optional[str] = None
    qr_code: Optional[str] = None
    department_id: Optional[int] = None
    manager: Optional[str] = None
    description: Optional[str] = None
    status: int = 1
    created_at: Optional[datetime] = None
    department: Optional[DepartmentOut] = None
    danger_sources: List[DangerSourceOut] = []


class RiskPointDetail(RiskPointOut):
    """风险点详情（含历史隐患统计）"""
    hazard_count: int = 0
    pending_hazard_count: int = 0


class RiskPointCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=100)
    location: Optional[str] = None
    category: Optional[str] = None
    risk_level: str = "黄"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    department_id: Optional[int] = None
    manager: Optional[str] = None
    description: Optional[str] = None


class RiskPointUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    location: Optional[str] = None
    category: Optional[str] = None
    risk_level: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    department_id: Optional[int] = None
    manager: Optional[str] = None
    description: Optional[str] = None
    status: Optional[int] = None


class DangerSourceCreate(BaseModel):
    risk_point_id: int
    name: str = Field(min_length=1, max_length=100)
    source_type: Optional[str] = None
    risk_level: str = "黄"
    description: Optional[str] = None
    control_measures: Optional[str] = None


class DangerSourceUpdate(BaseModel):
    name: Optional[str] = None
    source_type: Optional[str] = None
    risk_level: Optional[str] = None
    description: Optional[str] = None
    control_measures: Optional[str] = None
    status: Optional[int] = None


class ScanIn(BaseModel):
    """巡检扫码打卡"""
    qr_content: str = Field(min_length=1, max_length=255)
    check_result: str = "正常"
    description: Optional[str] = None
    task_id: Optional[int] = None
