# -*- coding: utf-8 -*-
"""
巡检机器人 - FastAPI 应用入口

启动方式:
    cd backend
    uvicorn app.main:app --reload --port 8000
或:
    python run.py
"""
import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.config import settings
from app.core.seed import seed_if_empty
from app.database import SessionLocal, init_db
from app.models.system import OperationLog


@asynccontextmanager
async def lifespan(_: FastAPI):
    """启动时建表并补齐基础种子数据（角色/部门/演示账号/数据字典）

    已有数据的表整表跳过，不会覆盖既有数据；INIT_DB_ON_STARTUP=false 可完全关闭。
    数据库不可达时只告警不阻断启动，免得连 /docs 都打不开。
    """
    if settings.INIT_DB_ON_STARTUP:
        try:
            init_db()
            db = SessionLocal()
            try:
                written = seed_if_empty(db)
            finally:
                db.close()
            if written:
                print(f"[启动] 已初始化基础数据: {'、'.join(written)}（演示账号 admin/123456，请尽快修改密码）")
        except Exception as e:
            print(f"[启动] 数据库初始化未完成，请检查 DATABASE_URL: {e}")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="安全生产隐患排查管理系统 - 小程序端 + PC管理后台 API",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS: 允许管理后台/小程序跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 本地文件存储静态访问: /static/xxx -> backend/uploads/xxx
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount(settings.STATIC_URL, StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

app.include_router(api_router)

# PC 管理后台静态页面: /admin -> 项目根目录 admin/
ADMIN_DIR = Path(__file__).resolve().parents[2] / "admin"
if ADMIN_DIR.exists():
    app.mount("/admin", StaticFiles(directory=str(ADMIN_DIR), html=True), name="admin")


# ---------- 操作日志中间件 ----------
@app.middleware("http")
async def operation_log_middleware(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    cost_ms = int((time.time() - start) * 1000)

    # 仅记录写操作与登录操作
    if request.method in ("POST", "PUT", "DELETE"):
        try:
            db = SessionLocal()
            auth = request.headers.get("Authorization", "")
            user_id, username = None, None
            if auth.startswith("Bearer "):
                from app.core import security
                try:
                    payload = security.decode_token(auth[7:])
                    user_id = int(payload.get("sub"))
                    username = payload.get("username", "")
                except Exception:
                    pass
            db.add(OperationLog(
                user_id=user_id,
                username=username,
                module=request.url.path.split("/")[3] if len(request.url.path.split("/")) > 3 else "",
                action=f"{request.method} {request.url.path}",
                method=request.method,
                url=request.url.path,
                ip=request.client.host if request.client else "",
                status=1 if response.status_code < 400 else 0,
                cost_ms=cost_ms,
            ))
            db.commit()
            db.close()
        except Exception:
            pass
    return response


# ---------- 统一异常处理 ----------

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """参数校验错误统一响应"""
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    msg = first.get("msg", "参数错误")
    detail = f"{loc}: {msg}" if loc else msg
    return JSONResponse(status_code=200, content={"code": 1, "message": f"参数错误 - {detail}", "data": None})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """业务异常统一响应格式 {code, message, data}"""
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": 1, "message": str(exc.detail), "data": None},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """兜底异常处理"""
    if isinstance(exc, Exception):
        traceback.print_exc()
    return JSONResponse(status_code=200, content={"code": 1, "message": f"服务器内部错误: {exc}", "data": None})


@app.get("/", summary="服务健康检查")
def health_check():
    return {"code": 0, "message": "巡检机器人 API 服务运行中", "data": {"status": "ok"}}


@app.get("/static/placeholder", include_in_schema=False)
def placeholder():
    """占位文件接口（避免空目录问题）"""
    return {"code": 0, "message": "ok"}
