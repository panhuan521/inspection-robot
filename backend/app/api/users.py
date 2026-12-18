# -*- coding: utf-8 -*-
"""
用户管理 / 部门管理 / 角色接口（管理员）
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models.user import Department, Role, User
from app.schemas.common import paginate
from app.schemas.user import (
    DepartmentCreate, DepartmentOut, RoleOut, UserCreate, UserOut, UserUpdate,
)
from app.core import security
from app.utils.response import ok

router = APIRouter(prefix="", tags=["用户与权限"])


# ---------- 角色 ----------

@router.get("/roles", summary="角色列表")
def list_roles(db: Session = Depends(get_db)):
    roles = db.query(Role).all()
    return ok([RoleOut.model_validate(r).model_dump(mode="json") for r in roles])


# ---------- 部门 ----------

@router.get("/departments", summary="部门列表")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).order_by(Department.id).all()
    return ok([DepartmentOut.model_validate(d).model_dump(mode="json") for d in depts])


@router.post("/departments", summary="新增部门")
def create_department(body: DepartmentCreate, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin"))):
    dept = Department(**body.model_dump())
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return ok(DepartmentOut.model_validate(dept).model_dump(mode="json"), message="部门创建成功")


@router.put("/departments/{dept_id}", summary="修改部门")
def update_department(dept_id: int, body: DepartmentCreate, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin"))):
    dept = db.get(Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="部门不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(dept, k, v)
    db.commit()
    db.refresh(dept)
    return ok(DepartmentOut.model_validate(dept).model_dump(mode="json"), message="部门修改成功")


@router.delete("/departments/{dept_id}", summary="删除部门")
def delete_department(dept_id: int, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("admin"))):
    dept = db.get(Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="部门不存在")
    if db.query(User).filter(User.department_id == dept_id).first():
        raise HTTPException(status_code=400, detail="该部门下存在用户，无法删除")
    db.delete(dept)
    db.commit()
    return ok(message="部门删除成功")


# ---------- 用户 ----------

@router.get("/users", summary="用户列表(分页)")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    keyword: str = Query("", description="搜索关键字(用户名/姓名/手机号)"),
    department_id: int | None = None,
    role_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
):
    q = db.query(User)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((User.username.like(like)) | (User.real_name.like(like)) | (User.mobile.like(like)))
    if department_id:
        q = q.filter(User.department_id == department_id)
    if role_id:
        q = q.filter(User.role_id == role_id)
    q = q.order_by(User.id.desc())
    items, total = paginate(q, page, page_size)
    data = {
        "total": total, "page": page, "page_size": page_size,
        "items": [UserOut.model_validate(u).model_dump(mode="json") for u in items],
    }
    return ok(data)


@router.post("/users", summary="新增用户(账号由管理员统一创建)")
def create_user(body: UserCreate, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin", "manager"))):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="账号已存在")
    if body.role_id and not db.get(Role, body.role_id):
        raise HTTPException(status_code=400, detail="角色不存在")
    data = body.model_dump(exclude={"password"})
    data["password_hash"] = security.hash_password(body.password)
    new_user = User(**data)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return ok(UserOut.model_validate(new_user).model_dump(mode="json"), message="用户创建成功")


@router.put("/users/{user_id}", summary="修改用户")
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin", "manager"))):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(target, k, v)
    db.commit()
    db.refresh(target)
    return ok(UserOut.model_validate(target).model_dump(mode="json"), message="用户修改成功")


@router.put("/users/{user_id}/status", summary="启用/禁用用户")
def toggle_user_status(user_id: int, status: int = Query(..., description="1启用 0禁用"),
                       db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="不能禁用当前登录账号")
    target.status = status
    db.commit()
    return ok(message="操作成功")


@router.delete("/users/{user_id}", summary="删除用户")
def delete_user(user_id: int, db: Session = Depends(get_db),
                user: User = Depends(require_roles("admin"))):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="不能删除当前登录账号")
    db.delete(target)
    db.commit()
    return ok(message="用户删除成功")
