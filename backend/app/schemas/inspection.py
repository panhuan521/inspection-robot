# -*- coding: utf-8 -*-
"""
巡检任务 / 巡检记录 / AI识别 / 系统管理 Schema
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.risk import RiskPointBrief
from app.schemas.user import UserOut


# ---------- 巡检 ----------

class InspectionTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    task_no: str
    title: str
    risk_point_id: Optional[int] = None
    frequency: str = "每周"
    assignee_id: Optional[int] = None
    plan_time: Optional[datetime] = None
    deadline: Optional[datetime] = None
    status: str = "待巡检"
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    risk_point: Optional[RiskPointBrief] = None
    assignee: Optional[UserOut] = None


class InspectionTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    risk_point_id: Optional[int] = None
    frequency: str = "每周"
    assignee_id: Optional[int] = None
    plan_time: Optional[datetime] = None
    deadline: Optional[datetime] = None
    remark: Optional[str] = None


class InspectionRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    task_id: Optional[int] = None
    risk_point_id: int
    inspector_id: int
    inspect_time: Optional[datetime] = None
    check_result: str = "正常"
    description: Optional[str] = None
    images: Optional[str] = None
    qr_content: Optional[str] = None
    risk_point: Optional[RiskPointBrief] = None
    inspector: Optional[UserOut] = None
    task: Optional[InspectionTaskOut] = None


# ---------- AI 识别 ----------

class AIRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    image_path: str
    hazard_type: Optional[str] = None
    risk_level: Optional[str] = None
    description: Optional[str] = None
    suggestion: Optional[str] = None
    confidence: Optional[int] = None
    source: Optional[str] = None
    status: str = "待处理"
    user_id: Optional[int] = None
    hazard_id: Optional[int] = None
    created_at: Optional[datetime] = None
    user: Optional[UserOut] = None


# ---------- 系统管理 ----------

class DictOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    dict_type: str
    dict_label: str
    dict_value: str
    sort: int = 0
    status: int = 1
    remark: Optional[str] = None


class DictCreate(BaseModel):
    dict_type: str = Field(min_length=1, max_length=50)
    dict_label: str = Field(min_length=1, max_length=50)
    dict_value: str = Field(min_length=1, max_length=50)
    sort: int = 0
    remark: Optional[str] = None


class DocOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    category: Optional[str] = None
    file_path: str
    file_name: Optional[str] = None
    file_size: int = 0
    file_type: Optional[str] = None
    download_count: int = 0
    status: int = 1
    created_at: Optional[datetime] = None


class DocCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Optional[str] = None


class OperationLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: Optional[int] = None
    username: Optional[str] = None
    module: Optional[str] = None
    action: Optional[str] = None
    method: Optional[str] = None
    url: Optional[str] = None
    ip: Optional[str] = None
    status: Optional[int] = None
    cost_ms: Optional[int] = None
    created_at: Optional[datetime] = None


class FeedbackCreate(BaseModel):
    """意见反馈提交"""
    content: str = Field(min_length=1, max_length=1000)
    contact: Optional[str] = Field(default=None, max_length=50)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: Optional[int] = None
    content: str
    contact: Optional[str] = None
    status: int = 0
    created_at: Optional[datetime] = None


# ---------- 看板 ----------

class DashboardSummary(BaseModel):
    risk_point_count: int = 0          # 风险点总数
    danger_source_count: int = 0       # 危险源总数
    pending_hazard_count: int = 0      # 待办隐患(待审核+待整改+整改中)
    my_hazard_count: int = 0           # 当前用户上报隐患数(随手拍)
    total_hazard_count: int = 0        # 隐患总数
    rectify_rate: float = 0.0          # 整改率
    today_inspection_count: int = 0    # 今日巡检次数
    today_report_count: int = 0        # 今日上报隐患数


class TrendItem(BaseModel):
    date: str
    report_count: int = 0
    resolve_count: int = 0
