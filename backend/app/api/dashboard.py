# -*- coding: utf-8 -*-
"""
数据看板接口: 全局统计 / 趋势 / 分布
"""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.hazard import Hazard
from app.models.inspection import InspectionRecord
from app.models.risk import DangerSource, RiskPoint
from app.models.user import User
from app.utils.response import ok

router = APIRouter(prefix="/dashboard", tags=["数据看板"])

PENDING_STATUS = ["待审核", "待整改", "整改中", "待验收"]


@router.get("/summary", summary="全局数据统计")
def dashboard_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """首页顶部统计卡片 + 管理后台看板核心指标"""
    risk_point_count = db.query(RiskPoint).filter(RiskPoint.status == 1).count()
    danger_source_count = db.query(DangerSource).filter(DangerSource.status == 1).count()
    pending_count = db.query(Hazard).filter(Hazard.status.in_(PENDING_STATUS)).count()
    my_hazard_count = db.query(Hazard).filter(Hazard.report_user_id == user.id).count()
    total_hazard_count = db.query(Hazard).count()

    resolved_count = db.query(Hazard).filter(Hazard.status == "已完成").count()
    rectify_rate = round(resolved_count / total_hazard_count * 100, 2) if total_hazard_count else 0.0

    today = date.today()
    today_inspection_count = db.query(InspectionRecord).filter(
        func.date(InspectionRecord.inspect_time) == today
    ).count()
    today_report_count = db.query(Hazard).filter(func.date(Hazard.report_time) == today).count()

    return ok({
        "risk_point_count": risk_point_count,
        "danger_source_count": danger_source_count,
        "pending_hazard_count": pending_count,
        "my_hazard_count": my_hazard_count,
        "total_hazard_count": total_hazard_count,
        "rectify_rate": rectify_rate,
        "today_inspection_count": today_inspection_count,
        "today_report_count": today_report_count,
    })


@router.get("/trend", summary="近7日隐患趋势")
def dashboard_trend(days: int = 7, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    items = []
    for i in range(days - 1, -1, -1):
        day = date.today() - timedelta(days=i)
        next_day = day + timedelta(days=1)
        report_count = db.query(Hazard).filter(
            Hazard.report_time >= day, Hazard.report_time < next_day
        ).count()
        resolve_count = db.query(Hazard).filter(
            Hazard.verify_time >= day, Hazard.verify_time < next_day
        ).count()
        items.append({
            "date": day.strftime("%m-%d"),
            "report_count": report_count,
            "resolve_count": resolve_count,
        })
    return ok(items)


@router.get("/risk-distribution", summary="风险点等级分布")
def risk_distribution(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(RiskPoint.risk_level, func.count(RiskPoint.id)).group_by(RiskPoint.risk_level).all()
    return ok({level: count for level, count in rows})


@router.get("/hazard-type-distribution", summary="隐患类型分布")
def hazard_type_distribution(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Hazard.hazard_type, func.count(Hazard.id)).group_by(Hazard.hazard_type).all()
    return ok({h_type: count for h_type, count in rows if h_type})


@router.get("/hazard-status-distribution", summary="隐患状态分布")
def hazard_status_distribution(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Hazard.status, func.count(Hazard.id)).group_by(Hazard.status).all()
    return ok({status: count for status, count in rows})
