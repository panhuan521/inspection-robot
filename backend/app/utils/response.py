# -*- coding: utf-8 -*-
"""
统一响应格式

成功: {"code": 0, "message": "success", "data": ...}
失败: {"code": 1, "message": "错误信息", "data": null}
"""
from typing import Any


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": 0, "message": message, "data": data}


def fail(message: str = "操作失败", code: int = 1, data: Any = None) -> dict:
    return {"code": code, "message": message, "data": data}
