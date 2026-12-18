# -*- coding: utf-8 -*-
"""
通用 Schema：分页
"""
from typing import Generic, List, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PageQuery(BaseModel):
    """分页查询参数"""
    page: int = 1
    page_size: int = 10


class PageResult(BaseModel, Generic[T]):
    """分页返回结果"""
    total: int = 0
    page: int = 1
    page_size: int = 10
    items: List[T] = []


def paginate(query, page: int, page_size: int):
    """执行分页查询，返回 (items, total)"""
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return items, total
