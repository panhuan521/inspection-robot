# -*- coding: utf-8 -*-
"""
巡检管理接口: 巡检任务制定 / 巡检记录查询 / 我的巡检
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.inspection import InspectionRecord, InspectionTask
from app.models.risk import RiskPoint
from app.models.user import User
from app.schemas.common import paginate
from app.schemas.inspection import InspectionRecordOut, InspectionTaskCreate, InspectionTaskOut
from app.utils.response import ok

router = APIRouter(prefix="/inspections", tags=["巡检管理"])


def _gen_task_no(db: Session) -> str:
    prefix = datetime.now().strftime("XJ%Y%m%d")
    count = db.query(InspectionTask).filter(InspectionTask.task_no.like(f"{prefix}%")).count() + 1
    return f"{prefix}{count:03d}"


# ---------- 巡检任务 ----------

@router.get("/tasks", summary="巡检任务列表(分页)")
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    status: str = Query("", description="待巡检/已巡检/超期"),
    assignee_id: int | None = None,
    keyword: str = Query(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(InspectionTask)
    if status:
        q = q.filter(InspectionTask.status == status)
    if assignee_id:
        q = q.filter(InspectionTask.assignee_id == assignee_id)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((InspectionTask.title.like(like)) | (InspectionTask.task_no.like(like)))
    if user.role and user.role.code in ("worker", "inspector"):
        q = q.filter(InspectionTask.assignee_id == user.id)
    q = q.order_by(InspectionTask.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [InspectionTaskOut.model_validate(t).model_dump(mode="json") for t in items],
    }
    return ok(data)


@router.post("/tasks", summary="制定巡检任务")
def create_task(body: InspectionTaskCreate, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin", "manager"))):
    if body.risk_point_id and not db.get(RiskPoint, body.risk_point_id):
        raise HTTPException(status_code=400, detail="风险点不存在")
    task = InspectionTask(
        task_no=_gen_task_no(db),
        title=body.title,
        risk_point_id=body.risk_point_id,
        frequency=body.frequency,
        assignee_id=body.assignee_id,
        plan_time=body.plan_time,
        deadline=body.deadline,
        remark=body.remark,
        created_by=user.id,
        status="待巡检",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return ok(InspectionTaskOut.model_validate(task).model_dump(mode="json"), message="任务创建成功")


@router.put("/tasks/{task_id}", summary="修改巡检任务")
def update_task(task_id: int, body: InspectionTaskCreate, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin", "manager"))):
    task = db.get(InspectionTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(task, k, v)
    db.commit()
    db.refresh(task)
    return ok(InspectionTaskOut.model_validate(task).model_dump(mode="json"), message="任务修改成功")


@router.delete("/tasks/{task_id}", summary="删除巡检任务")
def delete_task(task_id: int, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin", "manager"))):
    task = db.get(InspectionTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    db.delete(task)
    db.commit()
    return ok(message="任务删除成功")


@router.get("/mine/pending", summary="我的待巡检任务")
def my_pending_tasks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tasks = db.query(InspectionTask).filter(
        InspectionTask.assignee_id == user.id, InspectionTask.status == "待巡检"
    ).order_by(InspectionTask.deadline).all()
    return ok([InspectionTaskOut.model_validate(t).model_dump(mode="json") for t in tasks])


# ---------- 巡检记录 ----------

@router.get("/records", summary="巡检记录列表(分页, 支持按日期筛选)")
def list_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    start_date: str = Query("", description="开始日期 YYYY-MM-DD"),
    end_date: str = Query("", description="结束日期 YYYY-MM-DD"),
    check_result: str = Query(""),
    user_id: int | None = None,
    risk_point_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    q = db.query(InspectionRecord)
    if start_date:
        q = q.filter(InspectionRecord.inspect_time >= f"{start_date} 00:00:00")
    if end_date:
        q = q.filter(InspectionRecord.inspect_time <= f"{end_date} 23:59:59")
    if check_result:
        q = q.filter(InspectionRecord.check_result == check_result)
    if user_id:
        q = q.filter(InspectionRecord.inspector_id == user_id)
    if risk_point_id:
        q = q.filter(InspectionRecord.risk_point_id == risk_point_id)
    # 普通员工仅可查看自己的巡检记录
    if current.role and current.role.code == "worker":
        q = q.filter(InspectionRecord.inspector_id == current.id)
    q = q.order_by(InspectionRecord.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [InspectionRecordOut.model_validate(r).model_dump(mode="json") for r in items],
    }
    return ok(data)


@router.post("/records", summary="提交巡检记录(手动记录/扫码打卡记录)")
def create_record(
    risk_point_id: int = Query(...),
    task_id: int | None = None,
    check_result: str = Query("正常", description="正常/异常/存在隐患"),
    description: str = Query("", description="现场备注"),
    images: str = Query("", description="现场照片JSON数组字符串"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not db.get(RiskPoint, risk_point_id):
        raise HTTPException(status_code=400, detail="风险点不存在")
    record = InspectionRecord(
        task_id=task_id,
        risk_point_id=risk_point_id,
        inspector_id=user.id,
        inspect_time=datetime.now(),
        check_result=check_result,
        description=description,
        images=images or None,
    )
    db.add(record)
    if task_id:
        task = db.get(InspectionTask, task_id)
        if task:
            task.status = "已巡检"
    db.commit()
    db.refresh(record)
    return ok(InspectionRecordOut.model_validate(record).model_dump(mode="json"), message="巡检记录提交成功")
