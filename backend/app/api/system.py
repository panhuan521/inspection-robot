# -*- coding: utf-8 -*-
"""
系统管理接口: 字典配置 / 标化文档 / 操作日志
"""
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.system import Feedback, OperationLog, SysDict, SysDoc
from app.models.user import User
from app.schemas.common import paginate
from app.schemas.inspection import (
    DictCreate, DictOut, DocCreate, DocOut, FeedbackCreate, FeedbackOut,
    OperationLogOut,
)
from app.utils.response import ok

router = APIRouter(prefix="/system", tags=["系统管理"])


# ---------- 数据字典 ----------

@router.get("/dicts", summary="字典列表")
def list_dicts(dict_type: str = Query(""), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(SysDict)
    if dict_type:
        q = q.filter(SysDict.dict_type == dict_type)
    q = q.order_by(SysDict.dict_type, SysDict.sort)
    items = q.all()
    return ok([DictOut.model_validate(d).model_dump(mode="json") for d in items])


@router.get("/dicts/types", summary="字典类型列表")
def list_dict_types(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(SysDict.dict_type).distinct().all()
    return ok([r[0] for r in rows])


@router.post("/dicts", summary="新增字典项")
def create_dict(body: DictCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    item = SysDict(**body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return ok(DictOut.model_validate(item).model_dump(mode="json"), message="字典项创建成功")


@router.put("/dicts/{dict_id}", summary="修改字典项")
def update_dict(dict_id: int, body: DictCreate, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin"))):
    item = db.get(SysDict, dict_id)
    if not item:
        raise HTTPException(status_code=404, detail="字典项不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return ok(DictOut.model_validate(item).model_dump(mode="json"), message="字典项修改成功")


@router.delete("/dicts/{dict_id}", summary="删除字典项")
def delete_dict(dict_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    item = db.get(SysDict, dict_id)
    if not item:
        raise HTTPException(status_code=404, detail="字典项不存在")
    db.delete(item)
    db.commit()
    return ok(message="字典项删除成功")


# ---------- 标化文档 ----------

@router.get("/docs", summary="标化文档列表")
def list_docs(
    category: str = Query(""),
    keyword: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(SysDoc).filter(SysDoc.status == 1)
    if category:
        q = q.filter(SysDoc.category == category)
    if keyword:
        q = q.filter(SysDoc.title.like(f"%{keyword}%"))
    q = q.order_by(SysDoc.id.desc())
    items = q.all()
    return ok([DocOut.model_validate(d).model_dump(mode="json") for d in items])


@router.post("/docs", summary="上传标化文档")
def upload_doc(
    title: str = Query(...),
    category: str = Query("安全制度"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
):
    ext = Path(file.filename or "file.bin").suffix.lower()
    if ext not in (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt"):
        raise HTTPException(status_code=400, detail="不支持的文件类型")
    target_dir = settings.UPLOAD_DIR / "docs"
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}{ext}"
    target = target_dir / filename
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    doc = SysDoc(
        title=title,
        category=category,
        file_path=f"{settings.STATIC_URL}/docs/{filename}",
        file_name=file.filename,
        file_size=file.size or 0,
        file_type=ext.lstrip("."),
        publisher_id=user.id,
        status=1,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return ok(DocOut.model_validate(doc).model_dump(mode="json"), message="文档上传成功")


@router.delete("/docs/{doc_id}", summary="删除标化文档")
def delete_doc(doc_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "manager"))):
    doc = db.get(SysDoc, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    db.delete(doc)
    db.commit()
    return ok(message="文档删除成功")


@router.put("/docs/{doc_id}/download-count", summary="文档下载次数+1")
def increase_download_count(doc_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = db.get(SysDoc, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    doc.download_count += 1
    db.commit()
    return ok({"download_count": doc.download_count})


# ---------- 意见反馈 ----------

@router.post("/feedback", summary="提交意见反馈")
def submit_feedback(body: FeedbackCreate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    fb = Feedback(user_id=user.id, content=body.content, contact=body.contact)
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return ok({"id": fb.id}, message="反馈提交成功，感谢您的建议")


@router.get("/feedback", summary="意见反馈列表(管理端)")
def list_feedback(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    q = db.query(Feedback).order_by(Feedback.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [FeedbackOut.model_validate(f).model_dump(mode="json") for f in items],
    }
    return ok(data)


@router.put("/feedback/{fb_id}/done", summary="标记反馈已处理")
def mark_feedback_done(fb_id: int, db: Session = Depends(get_db),
                       user: User = Depends(require_roles("admin"))):
    fb = db.get(Feedback, fb_id)
    if not fb:
        raise HTTPException(status_code=404, detail="反馈不存在")
    fb.status = 1
    db.commit()
    return ok(message="已标记处理")


# ---------- 操作日志 ----------

@router.get("/logs", summary="操作日志(分页)")
def list_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    keyword: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    q = db.query(OperationLog)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((OperationLog.username.like(like)) | (OperationLog.module.like(like)) | (OperationLog.url.like(like)))
    q = q.order_by(OperationLog.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [OperationLogOut.model_validate(l).model_dump(mode="json") for l in items],
    }
    return ok(data)
