# -*- coding: utf-8 -*-
"""
FastAPI 依赖注入：当前用户 / 角色权限控制
"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core import security
from app.database import get_db
from app.models.user import User

# 支持从 Authorization: Bearer <token> 请求头取 Token
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """从请求头解析 Token 并返回当前登录用户"""
    cred_error = HTTPException(status_code=401, detail="登录已失效，请重新登录")
    if credentials is None:
        raise cred_error
    try:
        payload = security.decode_token(credentials.credentials)
        user_id = int(payload.get("sub"))
    except Exception:
        raise cred_error

    user = db.get(User, user_id)
    if user is None:
        raise cred_error
    if user.status != 1:
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")
    return user


def require_roles(*roles: str):
    """角色权限校验装饰器: @require_roles('admin', 'manager')"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role and user.role.code in roles:
            return user
        raise HTTPException(status_code=403, detail="无权限执行该操作")

    return checker
