# -*- coding: utf-8 -*-
"""
AI隐患识别接口: 图片识别 / 识别记录查询 / 统计 / 结果处理(修正/转隐患)
"""
import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.hazards import _add_process, _gen_hazard_no, _serialize_images
from app.config import settings
from app.core.ai_service import ai_service
from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.hazard import Hazard
from app.models.risk import RiskPoint
from app.models.system import AIRecord
from app.models.user import User
from app.schemas.common import paginate
from app.schemas.inspection import AIRecordOut
from app.utils.response import ok

router = APIRouter(prefix="/ai", tags=["AI识别"])


class AIRecordUpdate(BaseModel):
    """修正/编辑识别结果"""
    hazard_type: str | None = None
    risk_level: str | None = None
    description: str | None = None
    suggestion: str | None = None


class AIRecordConvert(BaseModel):
    """识别结果转为隐患上报"""
    title: str | None = None
    description: str | None = None
    risk_point_id: int | None = None
    danger_source_id: int | None = None


def _save_image(file: UploadFile, sub_dir: str = "ai") -> str:
    """保存上传图片到本地 uploads 目录，返回可访问 URL"""
    ext = Path(file.filename or "image.jpg").suffix.lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
        raise HTTPException(status_code=400, detail="仅支持 jpg/png/gif/bmp/webp 格式图片")
    target_dir = settings.UPLOAD_DIR / sub_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}{ext}"
    target = target_dir / filename
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    return f"{settings.STATIC_URL}/{sub_dir}/{filename}"


@router.post("/recognize", summary="AI隐患识别(上传图片)")
async def recognize_image(file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    """接收前端上传图片，返回隐患类别/风险等级/描述/整改建议，并存储识别记录"""
    if file.size and file.size > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=400, detail="图片超过10MB限制")

    image_url = _save_image(file, "ai")
    image_path = settings.UPLOAD_DIR / image_url.replace(f"{settings.STATIC_URL}/", "")

    try:
        result = ai_service.recognize(str(image_path))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI识别服务异常: {str(e)}")

    record = AIRecord(
        image_path=image_url,
        hazard_type=result["hazard_type"],
        risk_level=result["risk_level"],
        description=result["description"],
        suggestion=result["suggestion"],
        confidence=result.get("confidence", 85),
        result_json=json.dumps(result, ensure_ascii=False),
        status="待处理",
        user_id=user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return ok(AIRecordOut.model_validate(record).model_dump(mode="json"), message="识别成功")


@router.get("/records", summary="AI识别记录(分页)")
def list_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    status: str = Query("", description="待处理/已转为隐患/已忽略"),
    user_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(AIRecord)
    if status:
        q = q.filter(AIRecord.status == status)
    if user_id:
        q = q.filter(AIRecord.user_id == user_id)
    # 普通员工仅可查看自己的识别记录
    if user.role and user.role.code in ("worker", "inspector"):
        q = q.filter(AIRecord.user_id == user.id)
    q = q.order_by(AIRecord.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [AIRecordOut.model_validate(r).model_dump(mode="json") for r in items],
    }
    return ok(data)


@router.put("/records/{record_id}", summary="修正/编辑识别结果")
def update_record(record_id: int, body: AIRecordUpdate, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "manager"))):
    """人工修正 AI 返回的隐患类型/风险等级/描述/整改建议"""
    record = db.get(AIRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    if record.status == "已忽略":
        raise HTTPException(status_code=400, detail="已忽略的记录不可修改")
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(record, k, v)
    db.commit()
    return ok(AIRecordOut.model_validate(record).model_dump(mode="json"), message="识别结果已修正")


@router.post("/records/{record_id}/convert", summary="AI识别结果转为隐患上报")
def convert_to_hazard(record_id: int, body: AIRecordConvert, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin", "manager"))):
    """管理员将识别记录转为隐患，走正常隐患上报流程(待审核)"""
    record = db.get(AIRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    if record.status == "已转为隐患":
        raise HTTPException(status_code=400, detail="该记录已转为隐患")
    if record.status == "已忽略":
        raise HTTPException(status_code=400, detail="已忽略的记录不可转为隐患")
    if body.risk_point_id:
        rp = db.get(RiskPoint, body.risk_point_id)
        if not rp:
            raise HTTPException(status_code=400, detail="关联风险点不存在")

    title = body.title or f"{record.hazard_type or 'AI'}疑似隐患"
    hazard = Hazard(
        hazard_no=_gen_hazard_no(db),
        title=title,
        description=body.description or record.description,
        hazard_type=record.hazard_type,
        risk_level=record.risk_level or "一般",
        risk_point_id=body.risk_point_id,
        danger_source_id=body.danger_source_id,
        images=_serialize_images([record.image_path]),
        status="待审核",
        source="AI识别",
        report_user_id=user.id,
        ai_record_id=record.id,
    )
    db.add(hazard)
    db.flush()
    _add_process(db, hazard.id, "上报", user, f"由AI识别记录#{record.id}转为隐患: {title}")
    record.status = "已转为隐患"
    record.hazard_id = hazard.id
    db.commit()
    db.refresh(hazard)
    return ok({"hazard_id": hazard.id, "hazard_no": hazard.hazard_no}, message="已转为隐患")


@router.post("/records/{record_id}/ignore", summary="忽略识别记录")
def ignore_record(record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    record = db.get(AIRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    record.status = "已忽略"
    db.commit()
    return ok(message="已忽略该识别记录")


@router.delete("/records/{record_id}", summary="删除识别记录")
def delete_record(record_id: int, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "manager"))):
    record = db.get(AIRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    db.delete(record)
    db.commit()
    return ok(message="删除成功")


@router.get("/stats", summary="AI识别统计")
def ai_stats(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "manager"))):
    total = db.query(AIRecord).count()
    converted = db.query(AIRecord).filter(AIRecord.status == "已转为隐患").count()
    return ok({
        "total": total,
        "converted": converted,
        "ignored": db.query(AIRecord).filter(AIRecord.status == "已忽略").count(),
        # 识别后成功转为隐患的比例，作为"准确率"参考指标
        "convert_rate": round(converted / total * 100, 2) if total else 0,
    })
