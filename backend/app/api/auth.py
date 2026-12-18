# -*- coding: utf-8 -*-
"""
认证接口: 账号密码登录 / 微信登录 / 当前用户 / 修改密码
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core import security, wechat
from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import Role, User
from app.schemas.user import (
    ChangePassword, LoginIn, LoginOut, UserOut, UserProfileUpdate, WechatLoginIn,
)
from app.utils.response import ok

router = APIRouter(prefix="/auth", tags=["认证"])


def _issue_login(db: Session, user: User) -> dict:
    """刷新登录时间并签发 Token，账号密码登录与微信登录共用"""
    user.last_login_at = datetime.now()
    db.commit()
    token = security.create_access_token(user.id, user.username, user.role.code if user.role else "")
    return ok(LoginOut(token=token, user=UserOut.model_validate(user)).model_dump(mode="json"))


@router.post("/login", summary="账号密码登录")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if user is None or not security.verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=400, detail="用户名或密码错误")
    if user.status != 1:
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")
    return _issue_login(db, user)


def _register_wechat_user(db: Session, openid: str) -> User:
    """openid 首次登录时自动注册为员工账号

    密码哈希写成随机值而非固定弱口令: 该账号只应通过微信登录，
    否则任何人都能用 "wx_xxxx / 123456" 从账号密码入口登进来。
    """
    worker_role = db.query(Role).filter(Role.code == "worker").first()
    username = f"wx_{openid[-10:]}"
    if db.query(User).filter(User.username == username).first():
        username = f"{username}_{uuid.uuid4().hex[:4]}"
    user = User(
        username=username,
        password_hash=security.hash_password(uuid.uuid4().hex),
        real_name=f"微信用户{openid[-4:]}",
        openid=openid,
        role_id=worker_role.id if worker_role else None,
        status=1,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/wechat-login", summary="微信小程序登录")
def wechat_login(body: WechatLoginIn, db: Session = Depends(get_db)):
    """
    微信登录流程:
    1. 小程序端 wx.login() 获取 code 后提交
    2. 服务端用 code 向微信换取 openid（见 app/core/wechat.py），不接受客户端直传
    3. openid 未绑定账号时自动注册为员工(worker)
    """
    try:
        openid = wechat.code2openid(body.code)
    except wechat.WechatLoginError as e:
        raise HTTPException(status_code=400, detail=str(e))

    user = db.query(User).filter(User.openid == openid).first()
    if user is None:
        user = _register_wechat_user(db, openid)
    elif user.status != 1:
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")

    return _issue_login(db, user)


@router.get("/me", summary="获取当前用户信息")
def get_me(user: User = Depends(get_current_user)):
    return ok(UserOut.model_validate(user).model_dump(mode="json"))


@router.put("/me", summary="修改个人资料")
def update_me(body: UserProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(user, k, v)
    db.commit()
    db.refresh(user)
    return ok(UserOut.model_validate(user).model_dump(mode="json"))


@router.put("/password", summary="修改密码")
def change_password(body: ChangePassword, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not security.verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    user.password_hash = security.hash_password(body.new_password)
    db.commit()
    return ok(message="密码修改成功")
