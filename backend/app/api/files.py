# -*- coding: utf-8 -*-
"""
文件上传接口: 隐患图片 / 现场照片 / 标化文档
"""
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.utils.response import ok

router = APIRouter(prefix="/files", tags=["文件上传"])

ALLOWED_IMAGE = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
ALLOWED_DOC = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt"}


def _save(file: UploadFile, sub_dir: str, allowed: set) -> str:
    ext = Path(file.filename or "file.bin").suffix.lower()
    if ext not in allowed:
        raise HTTPException(status_code=400, detail="不支持的文件类型")
    if file.size and file.size > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=400, detail="文件超过10MB限制")
    target_dir = settings.UPLOAD_DIR / sub_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}{ext}"
    target = target_dir / filename
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    return f"{settings.STATIC_URL}/{sub_dir}/{filename}"


@router.post("/image", summary="上传图片(隐患/巡检照片)")
def upload_image(file: UploadFile = File(...), db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    url = _save(file, "images", ALLOWED_IMAGE)
    return ok({"url": url, "size": file.size}, message="上传成功")


@router.post("/doc", summary="上传标化文档")
def upload_doc(file: UploadFile = File(...), db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    url = _save(file, "docs", ALLOWED_DOC)
    return ok({"url": url, "size": file.size}, message="上传成功")
