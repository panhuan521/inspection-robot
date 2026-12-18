# -*- coding: utf-8 -*-
"""
风险点管理接口: 增删改查 / 二维码生成 / 扫码打卡 / 危险源配置
"""
import io
import uuid
from datetime import datetime

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.hazard import Hazard
from app.models.inspection import InspectionRecord
from app.models.risk import DangerSource, RiskPoint
from app.models.user import User
from app.schemas.common import paginate
from app.schemas.risk import (
    DangerSourceCreate, DangerSourceOut, DangerSourceUpdate, RiskPointCreate,
    RiskPointDetail, RiskPointOut, RiskPointUpdate, ScanIn,
)
from app.utils.response import ok

router = APIRouter(prefix="", tags=["风险点管理"])


# ---------- 风险点 ----------

@router.get("/risk-points", summary="风险点列表(分页)")
def list_risk_points(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    keyword: str = Query(""),
    category: str = Query(""),
    risk_level: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(RiskPoint).filter(RiskPoint.status == 1)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((RiskPoint.name.like(like)) | (RiskPoint.code.like(like)) | (RiskPoint.location.like(like)))
    if category:
        q = q.filter(RiskPoint.category == category)
    if risk_level:
        q = q.filter(RiskPoint.risk_level == risk_level)
    q = q.order_by(RiskPoint.id)
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [RiskPointOut.model_validate(r).model_dump(mode="json") for r in items],
    }
    return ok(data)


@router.get("/risk-points/all", summary="风险点全量列表(下拉选择用)")
def all_risk_points(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    items = db.query(RiskPoint).filter(RiskPoint.status == 1).order_by(RiskPoint.id).all()
    return ok([RiskPointOut.model_validate(r).model_dump(mode="json") for r in items])


@router.get("/risk-points/{risk_point_id}", summary="风险点详情(含危险源/历史隐患)")
def get_risk_point(risk_point_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rp = db.get(RiskPoint, risk_point_id)
    if not rp or rp.status != 1:
        raise HTTPException(status_code=404, detail="风险点不存在")
    hazard_count = db.query(Hazard).filter(Hazard.risk_point_id == rp.id).count()
    pending_count = db.query(Hazard).filter(
        Hazard.risk_point_id == rp.id, Hazard.status.in_(["待审核", "待整改", "整改中", "待验收"])
    ).count()
    data = RiskPointDetail.model_validate(rp).model_dump(mode="json")
    data["hazard_count"] = hazard_count
    data["pending_hazard_count"] = pending_count
    # 历史隐患记录
    hazards = db.query(Hazard).filter(Hazard.risk_point_id == rp.id).order_by(Hazard.id.desc()).limit(20).all()
    from app.schemas.hazard import HazardOut
    data["hazards"] = [HazardOut.model_validate(h).model_dump(mode="json") for h in hazards]
    return ok(data)


@router.post("/risk-points", summary="新增风险点")
def create_risk_point(body: RiskPointCreate, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin", "manager"))):
    if db.query(RiskPoint).filter(RiskPoint.code == body.code).first():
        raise HTTPException(status_code=400, detail="风险点编码已存在")
    data = body.model_dump()
    data["qr_content"] = f"RISK:{body.code}:{body.name}"
    rp = RiskPoint(**data)
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return ok(RiskPointOut.model_validate(rp).model_dump(mode="json"), message="风险点创建成功")


@router.put("/risk-points/{risk_point_id}", summary="修改风险点")
def update_risk_point(risk_point_id: int, body: RiskPointUpdate, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin", "manager"))):
    rp = db.get(RiskPoint, risk_point_id)
    if not rp:
        raise HTTPException(status_code=404, detail="风险点不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "code" and v and v != rp.code:
            if db.query(RiskPoint).filter(RiskPoint.code == v).first():
                raise HTTPException(status_code=400, detail="风险点编码已存在")
        if v is not None:
            setattr(rp, k, v)
    db.commit()
    db.refresh(rp)
    return ok(RiskPointOut.model_validate(rp).model_dump(mode="json"), message="风险点修改成功")


@router.delete("/risk-points/{risk_point_id}", summary="删除风险点")
def delete_risk_point(risk_point_id: int, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin", "manager"))):
    rp = db.get(RiskPoint, risk_point_id)
    if not rp:
        raise HTTPException(status_code=404, detail="风险点不存在")
    if db.query(Hazard).filter(Hazard.risk_point_id == risk_point_id).first():
        raise HTTPException(status_code=400, detail="该风险点下存在隐患记录，无法删除")
    db.query(DangerSource).filter(DangerSource.risk_point_id == risk_point_id).delete()
    db.delete(rp)
    db.commit()
    return ok(message="风险点删除成功")


@router.get("/risk-points/{risk_point_id}/qrcode", summary="生成/获取风险点二维码")
def get_qrcode(risk_point_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rp = db.get(RiskPoint, risk_point_id)
    if not rp:
        raise HTTPException(status_code=404, detail="风险点不存在")
    if not rp.qr_content:
        rp.qr_content = f"RISK:{rp.code}:{rp.name}"
        db.commit()
    # 生成二维码 PNG（直接返回图片）
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(rp.qr_content)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/risk-points/scan", summary="巡检扫码打卡")
def scan_risk_point(body: ScanIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """扫描风险点二维码完成现场巡检打卡，记录巡检时间、巡检人、现场备注"""
    qr_content = body.qr_content.strip()
    rp = db.query(RiskPoint).filter(
        (RiskPoint.qr_content == qr_content) | (RiskPoint.code == qr_content)
    ).first()
    if not rp:
        raise HTTPException(status_code=404, detail="二维码无效，未匹配到风险点")

    record = InspectionRecord(
        task_id=body.task_id,
        risk_point_id=rp.id,
        inspector_id=user.id,
        inspect_time=datetime.now(),
        check_result=body.check_result,
        description=body.description,
        qr_content=qr_content,
    )
    db.add(record)
    # 关联巡检任务时，自动将任务置为已巡检
    if body.task_id:
        from app.models.inspection import InspectionTask
        task = db.get(InspectionTask, body.task_id)
        if task:
            task.status = "已巡检"
    db.commit()
    db.refresh(record)
    return ok({
        "record_id": record.id,
        "risk_point": RiskPointOut.model_validate(rp).model_dump(mode="json"),
        "check_result": body.check_result,
    }, message="巡检打卡成功")


# ---------- 危险源 ----------

@router.get("/danger-sources", summary="危险源列表")
def list_danger_sources(risk_point_id: int | None = None, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    q = db.query(DangerSource).filter(DangerSource.status == 1)
    if risk_point_id:
        q = q.filter(DangerSource.risk_point_id == risk_point_id)
    items = q.order_by(DangerSource.id).all()
    return ok([DangerSourceOut.model_validate(d).model_dump(mode="json") for d in items])


@router.post("/danger-sources", summary="新增危险源")
def create_danger_source(body: DangerSourceCreate, db: Session = Depends(get_db),
                         user: User = Depends(require_roles("admin", "manager"))):
    if not db.get(RiskPoint, body.risk_point_id):
        raise HTTPException(status_code=400, detail="风险点不存在")
    ds = DangerSource(**body.model_dump())
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return ok(DangerSourceOut.model_validate(ds).model_dump(mode="json"), message="危险源创建成功")


@router.put("/danger-sources/{source_id}", summary="修改危险源")
def update_danger_source(source_id: int, body: DangerSourceUpdate, db: Session = Depends(get_db),
                         user: User = Depends(require_roles("admin", "manager"))):
    ds = db.get(DangerSource, source_id)
    if not ds:
        raise HTTPException(status_code=404, detail="危险源不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(ds, k, v)
    db.commit()
    db.refresh(ds)
    return ok(DangerSourceOut.model_validate(ds).model_dump(mode="json"), message="危险源修改成功")


@router.delete("/danger-sources/{source_id}", summary="删除危险源")
def delete_danger_source(source_id: int, db: Session = Depends(get_db),
                         user: User = Depends(require_roles("admin", "manager"))):
    ds = db.get(DangerSource, source_id)
    if not ds:
        raise HTTPException(status_code=404, detail="危险源不存在")
    db.delete(ds)
    db.commit()
    return ok(message="危险源删除成功")
