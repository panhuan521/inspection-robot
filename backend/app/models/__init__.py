# -*- coding: utf-8 -*-
"""
模型统一导出
"""
from app.models.user import Department, Role, User
from app.models.risk import DangerSource, RiskPoint
from app.models.hazard import Hazard, HazardProcess
from app.models.inspection import InspectionRecord, InspectionTask
from app.models.system import AIRecord, Feedback, OperationLog, SysDict, SysDoc

__all__ = [
    "Department", "Role", "User",
    "RiskPoint", "DangerSource",
    "Hazard", "HazardProcess",
    "InspectionTask", "InspectionRecord",
    "AIRecord", "SysDict", "SysDoc", "OperationLog", "Feedback",
]
