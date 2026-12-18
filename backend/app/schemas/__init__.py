# -*- coding: utf-8 -*-
"""
Schema 统一导出
"""
from app.schemas.common import PageQuery, PageResult, paginate
from app.schemas.user import (
    ChangePassword, DepartmentCreate, DepartmentOut, LoginIn, LoginOut,
    RoleOut, UserCreate, UserOut, UserProfileUpdate, UserUpdate, WechatLoginIn,
)
from app.schemas.hazard import (
    HazardAssign, HazardAudit, HazardCreate, HazardOut, HazardProcessOut,
    HazardRectifyFinish, HazardRectifyStart, HazardVerify,
)
from app.schemas.risk import (
    DangerSourceCreate, DangerSourceOut, DangerSourceUpdate,
    RiskPointCreate, RiskPointDetail, RiskPointOut, RiskPointUpdate, ScanIn,
)
from app.schemas.inspection import (
    AIRecordOut, DashboardSummary, DictCreate, DictOut, DocCreate, DocOut,
    InspectionRecordOut, InspectionTaskCreate, InspectionTaskOut,
    OperationLogOut, TrendItem,
)

__all__ = [
    "PageQuery", "PageResult", "paginate",
    "ChangePassword", "DepartmentCreate", "DepartmentOut", "LoginIn", "LoginOut",
    "RoleOut", "UserCreate", "UserOut", "UserProfileUpdate", "UserUpdate", "WechatLoginIn",
    "HazardAssign", "HazardAudit", "HazardCreate", "HazardOut", "HazardProcessOut",
    "HazardRectifyFinish", "HazardRectifyStart", "HazardVerify",
    "DangerSourceCreate", "DangerSourceOut", "DangerSourceUpdate",
    "RiskPointCreate", "RiskPointDetail", "RiskPointOut", "RiskPointUpdate", "ScanIn",
    "AIRecordOut", "DashboardSummary", "DictCreate", "DictOut", "DocCreate", "DocOut",
    "InspectionRecordOut", "InspectionTaskCreate", "InspectionTaskOut",
    "OperationLogOut", "TrendItem",
]
