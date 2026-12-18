# -*- coding: utf-8 -*-
"""
API 路由聚合
"""
from fastapi import APIRouter

from app.api import (
    ai_records, auth, dashboard, files, hazards, inspections, risk_points,
    system, users,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/api")
api_router.include_router(users.router, prefix="/api")
api_router.include_router(hazards.router, prefix="/api")
api_router.include_router(risk_points.router, prefix="/api")
api_router.include_router(inspections.router, prefix="/api")
api_router.include_router(ai_records.router, prefix="/api")
api_router.include_router(dashboard.router, prefix="/api")
api_router.include_router(files.router, prefix="/api")
api_router.include_router(system.router, prefix="/api")
