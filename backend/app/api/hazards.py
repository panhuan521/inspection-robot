# -*- coding: utf-8 -*-
"""
隐患管理接口: 上报 / 列表 / 详情 / 审核 / 分配整改 / 整改 / 验收销号 / 导出
"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.hazard import Hazard, HazardProcess
from app.models.risk import RiskPoint
from app.models.system import AIRecord
from app.models.user import User
from app.schemas.common import paginate
from app.schemas.hazard import (
    HazardAssign, HazardAudit, HazardCreate, HazardOut, HazardRectifyFinish,
    HazardRectifyStart, HazardVerify,
)
from app.utils.response import ok

router = APIRouter(prefix="/hazards", tags=["隐患管理"])

# 常规用户可操作的状态流转目标
VALID_STATUS = ["待审核", "待整改", "整改中", "待验收", "已完成", "已驳回"]


def _gen_hazard_no(db: Session) -> str:
    """生成唯一隐患编号: YH + 日期 + 当日序号（自动避开已占用的序号）"""
    prefix = datetime.now().strftime("YH%Y%m%d")
    used = {row[0] for row in db.query(Hazard.hazard_no).filter(Hazard.hazard_no.like(f"{prefix}%")).all()}
    seq = 1
    while f"{prefix}{seq:03d}" in used:
        seq += 1
    return f"{prefix}{seq:03d}"


def _add_process(db: Session, hazard_id: int, action: str, user: User, remark: str = "", images: str = None):
    """记录隐患处理流水"""
    db.add(HazardProcess(hazard_id=hazard_id, action=action, user_id=user.id, remark=remark, images=images))


def _serialize_images(images) -> str | None:
    """图片数组 -> JSON 字符串"""
    if not images:
        return None
    return json.dumps(images, ensure_ascii=False)


@router.get("", summary="隐患列表(分页+筛选)")
def list_hazards(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    status: str = Query("", description="按状态筛选"),
    hazard_type: str = Query(""),
    risk_level: str = Query(""),
    keyword: str = Query("", description="标题/编号关键字"),
    risk_point_id: int | None = None,
    report_user_id: int | None = None,
    source: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(Hazard)
    if status:
        q = q.filter(Hazard.status == status)
    if hazard_type:
        q = q.filter(Hazard.hazard_type == hazard_type)
    if risk_level:
        q = q.filter(Hazard.risk_level == risk_level)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((Hazard.title.like(like)) | (Hazard.hazard_no.like(like)))
    if risk_point_id:
        q = q.filter(Hazard.risk_point_id == risk_point_id)
    if source:
        q = q.filter(Hazard.source == source)
    # 普通用户仅可查看自己上报/负责整改的隐患；管理员可见全部
    if user.role and user.role.code in ("worker",):
        q = q.filter(Hazard.report_user_id == user.id)
    elif user.role and user.role.code == "inspector":
        q = q.filter((Hazard.report_user_id == user.id) | (Hazard.rectify_user_id == user.id))
    q = q.order_by(Hazard.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [HazardOut.model_validate(h).model_dump(mode="json") for h in items],
    }
    return ok(data)


@router.get("/stats", summary="隐患状态统计")
def hazard_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Hazard)
    if user.role and user.role.code in ("worker", "inspector"):
        q = q.filter((Hazard.report_user_id == user.id) | (Hazard.rectify_user_id == user.id))
    stats = {}
    for status in VALID_STATUS:
        stats[status] = q.filter(Hazard.status == status).count()
    stats["total"] = q.count()
    return ok(stats)


@router.get("/{hazard_id}", summary="隐患详情")
def get_hazard(hazard_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    return ok(HazardOut.model_validate(hazard).model_dump(mode="json"))


@router.post("", summary="上报隐患")
def create_hazard(body: HazardCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if body.risk_point_id and not db.get(RiskPoint, body.risk_point_id):
        raise HTTPException(status_code=400, detail="关联风险点不存在")
    hazard = Hazard(
        hazard_no=_gen_hazard_no(db),
        title=body.title,
        description=body.description,
        hazard_type=body.hazard_type,
        risk_level=body.risk_level or "一般",
        risk_point_id=body.risk_point_id,
        danger_source_id=body.danger_source_id,
        images=_serialize_images(body.images),
        status="待审核",
        source=body.source or "随手拍",
        report_user_id=user.id,
        ai_record_id=body.ai_record_id,
    )
    db.add(hazard)
    db.flush()
    _add_process(db, hazard.id, "上报", user, body.description or "隐患上报")
    # 若由 AI 识别记录一键转上报，则回写关联状态
    if body.ai_record_id:
        ai = db.get(AIRecord, body.ai_record_id)
        if ai:
            ai.status = "已转为隐患"
            ai.hazard_id = hazard.id
    db.commit()
    db.refresh(hazard)
    return ok(HazardOut.model_validate(hazard).model_dump(mode="json"), message="隐患上报成功")


@router.put("/{hazard_id}", summary="修改隐患(仅待审核/已驳回状态)")
def update_hazard(hazard_id: int, body: HazardCreate, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status not in ("待审核", "已驳回"):
        raise HTTPException(status_code=400, detail="当前状态不可修改")
    if hazard.report_user_id != user.id and not (user.role and user.role.code == "admin"):
        raise HTTPException(status_code=403, detail="无权修改该隐患")
    for k, v in body.model_dump(exclude_unset=True, exclude={"source"}).items():
        if k == "images":
            v = _serialize_images(v)
        if v is not None:
            setattr(hazard, k, v)
    db.commit()
    db.refresh(hazard)
    return ok(HazardOut.model_validate(hazard).model_dump(mode="json"), message="修改成功")


@router.post("/{hazard_id}/audit", summary="审核隐患")
def audit_hazard(hazard_id: int, body: HazardAudit, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("admin", "manager"))):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status != "待审核":
        raise HTTPException(status_code=400, detail="仅待审核状态可审核")
    if body.passed:
        hazard.status = "待整改"
        if body.risk_level:
            hazard.risk_level = body.risk_level
        _add_process(db, hazard.id, "审核", user, body.remark or "审核通过")
    else:
        hazard.status = "已驳回"
        _add_process(db, hazard.id, "驳回", user, body.remark or "审核不通过")
    hazard.audit_user_id = user.id
    hazard.audit_time = datetime.now()
    hazard.audit_remark = body.remark
    db.commit()
    return ok(message="审核成功")


@router.post("/{hazard_id}/assign", summary="分配整改")
def assign_hazard(hazard_id: int, body: HazardAssign, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "manager"))):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status not in ("待整改", "待验收"):
        raise HTTPException(status_code=400, detail="当前状态不可分配整改")
    if not db.get(User, body.rectify_user_id):
        raise HTTPException(status_code=400, detail="整改负责人不存在")
    hazard.rectify_user_id = body.rectify_user_id
    if body.rectify_deadline:
        hazard.rectify_deadline = body.rectify_deadline
    _add_process(db, hazard.id, "分配", user, body.remark or f"分配给整改负责人(ID:{body.rectify_user_id})")
    db.commit()
    return ok(message="分配成功")


@router.post("/{hazard_id}/rectify-start", summary="开始整改")
def rectify_start(hazard_id: int, body: HazardRectifyStart, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status != "待整改":
        raise HTTPException(status_code=400, detail="仅待整改状态可开始整改")
    if hazard.rectify_user_id and hazard.rectify_user_id != user.id and not (
            user.role and user.role.code in ("admin", "manager")) and hazard.report_user_id != user.id:
        raise HTTPException(status_code=403, detail="非整改负责人")
    hazard.status = "整改中"
    hazard.rectify_start_time = datetime.now()
    _add_process(db, hazard.id, "整改", user, body.remark or "开始整改")
    db.commit()
    return ok(message="已开始整改")


@router.post("/{hazard_id}/rectify-finish", summary="提交整改完成")
def rectify_finish(hazard_id: int, body: HazardRectifyFinish, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status != "整改中":
        raise HTTPException(status_code=400, detail="仅整改中状态可提交整改")
    if hazard.rectify_user_id and hazard.rectify_user_id != user.id and not (
            user.role and user.role.code in ("admin", "manager")) and hazard.report_user_id != user.id:
        raise HTTPException(status_code=403, detail="非整改负责人")
    hazard.status = "待验收"
    hazard.rectify_measures = body.measures
    hazard.rectify_images = _serialize_images(body.images)
    hazard.rectify_finish_time = datetime.now()
    _add_process(db, hazard.id, "整改", user, body.remark or "提交整改完成", hazard.rectify_images)
    db.commit()
    return ok(message="整改完成，等待验收")


@router.post("/{hazard_id}/verify", summary="验收销号")
def verify_hazard(hazard_id: int, body: HazardVerify, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "manager"))):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    if hazard.status != "待验收":
        raise HTTPException(status_code=400, detail="仅待验收状态可验收")
    if body.passed:
        hazard.status = "已完成"
        _add_process(db, hazard.id, "验收", user, body.remark or "验收通过，隐患销号")
    else:
        hazard.status = "整改中"
        _add_process(db, hazard.id, "验收", user, body.remark or "验收不通过，退回重新整改")
    hazard.verify_user_id = user.id
    hazard.verify_time = datetime.now()
    hazard.verify_remark = body.remark
    db.commit()
    return ok(message="验收成功")


@router.delete("/{hazard_id}", summary="删除隐患(管理员)")
def delete_hazard(hazard_id: int, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin"))):
    hazard = db.get(Hazard, hazard_id)
    if not hazard:
        raise HTTPException(status_code=404, detail="隐患不存在")
    db.query(HazardProcess).filter(HazardProcess.hazard_id == hazard_id).delete()
    db.delete(hazard)
    db.commit()
    return ok(message="删除成功")


@router.get("/export/table", summary="导出隐患报表(Excel)")
def export_hazards(
    status: str = Query(""),
    keyword: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
):
    """导出符合筛选条件的隐患列表为 Excel 文件"""
    from io import BytesIO

    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    q = db.query(Hazard)
    if status:
        q = q.filter(Hazard.status == status)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((Hazard.title.like(like)) | (Hazard.hazard_no.like(like)))
    hazards = q.order_by(Hazard.id.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "隐患清单"
    headers = ["隐患编号", "标题", "类型", "风险等级", "状态", "来源", "上报人", "上报时间", "风险点", "整改负责人", "整改期限", "整改措施", "验收时间"]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="4472C4")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    for h in hazards:
        ws.append([
            h.hazard_no, h.title, h.hazard_type or "", h.risk_level, h.status, h.source or "",
            h.reporter.real_name if h.reporter else "", h.report_time,
            h.risk_point.name if h.risk_point else "",
            h.rectifier.real_name if h.rectifier else "",
            h.rectify_deadline, h.rectify_measures or "", h.verify_time or "",
        ])
    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len * 2 + 4, 10), 40)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    from urllib.parse import quote
    filename = f"隐患报表_{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
