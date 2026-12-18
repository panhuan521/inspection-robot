# -*- coding: utf-8 -*-
"""
基础种子数据: 角色 / 部门 / 演示账号 / 数据字典

用途: 空库首次启动时补齐登录与下拉框所需的最小数据集，
     使 SQLite 本地试用、以及尚未导入 init.sql 的 MySQL 都能直接跑起来。
     业务演示数据（风险点/隐患/巡检等）不在这里，仍由 backend/sql/init.sql
     或项目根目录的 seed_remote_data.py 负责。

注意: 本文件与 backend/sql/init.sql 的种子段是同一份数据的两种载体，
     修改任一处都必须同步另一处，否则 MySQL 与 SQLite 环境行为会分叉。
"""
from sqlalchemy.orm import Session

from app.models.system import SysDict
from app.models.user import Department, Role, User

# bcrypt("123456")，与 init.sql 中种子账号使用同一哈希（backend/selfcheck.py 会校验它）
DEFAULT_PASSWORD_HASH = "$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6"

# (code, name, description)
ROLES = [
    ("admin", "系统管理员", "拥有系统全部权限"),
    ("manager", "安全管理员", "负责隐患审核、整改分配、验收销号"),
    ("inspector", "巡检员", "负责现场巡检打卡、隐患上报"),
    ("worker", "员工", "隐患上报、随手拍"),
]

# (name, leader, phone, remark)
DEPARTMENTS = [
    ("安全管理部", "王五", "13800000005", "安全监督管理部门"),
    ("生产一部", "张三", "13800000001", "生产车间一部"),
    ("生产二部", "李四", "13800000002", "生产车间二部"),
    ("设备部", "赵六", "13800000006", "设备维护保养部门"),
    ("综合管理部", "孙七", "13800000007", "行政后勤管理部门"),
]

# (username, real_name, mobile, 部门序号[1-based，对应 DEPARTMENTS 顺序], 角色code)
USERS = [
    ("admin", "系统管理员", "13900000000", 1, "admin"),
    ("zhangsan", "张三", "13800000001", 2, "worker"),
    ("lisi", "李四", "13800000002", 3, "inspector"),
    ("wangwu", "王五", "13800000005", 1, "manager"),
    ("zhaoliu", "赵六", "13800000006", 4, "inspector"),
    ("sunqi", "孙七", "13800000007", 5, "worker"),
]

# (dict_type, dict_label, dict_value)，逐条对应 init.sql；sort 按同类型内出现顺序自动生成
DICTS = [
    ("hazard_type", "电气安全", "电气安全"),
    ("hazard_type", "消防安全", "消防安全"),
    ("hazard_type", "机械安全", "机械安全"),
    ("hazard_type", "危化品安全", "危化品安全"),
    ("hazard_type", "高处作业", "高处作业"),
    ("hazard_type", "安全防护", "安全防护"),
    ("hazard_type", "环境隐患", "环境隐患"),
    ("hazard_type", "其他", "其他"),
    ("hazard_level", "重大", "重大"),
    ("hazard_level", "较大", "较大"),
    ("hazard_level", "一般", "一般"),
    ("hazard_level", "低", "低"),
    ("hazard_status", "待审核", "待审核"),
    ("hazard_status", "待整改", "待整改"),
    ("hazard_status", "整改中", "整改中"),
    ("hazard_status", "待验收", "待验收"),
    ("hazard_status", "已完成", "已完成"),
    ("hazard_status", "已驳回", "已驳回"),
    # risk_level 在 init.sql 里标签为单字、值为中文说明，此处保持一致
    ("risk_level", "红", "红色(重大风险)"),
    ("risk_level", "橙", "橙色(较大风险)"),
    ("risk_level", "黄", "黄色(一般风险)"),
    ("risk_level", "蓝", "蓝色(低风险)"),
    ("risk_point_category", "生产车间", "生产车间"),
    ("risk_point_category", "仓储区域", "仓储区域"),
    ("risk_point_category", "危化品区", "危化品区"),
    ("risk_point_category", "特种设备", "特种设备"),
    ("risk_point_category", "办公区域", "办公区域"),
    ("risk_point_category", "其他区域", "其他区域"),
    ("inspection_result", "正常", "正常"),
    ("inspection_result", "异常", "异常"),
    ("inspection_result", "存在隐患", "存在隐患"),
    ("doc_category", "安全制度", "安全制度"),
    ("doc_category", "规范文件", "规范文件"),
    ("doc_category", "检查标准", "检查标准"),
    ("doc_category", "应急预案", "应急预案"),
    ("inspection_frequency", "每日", "每日"),
    ("inspection_frequency", "每周", "每周"),
    ("inspection_frequency", "每月", "每月"),
]


def _dict_rows():
    """按 DICTS 顺序生成 SysDict，sort 在每个 dict_type 内从 1 递增"""
    seq = {}
    for dict_type, label, value in DICTS:
        seq[dict_type] = seq.get(dict_type, 0) + 1
        yield SysDict(dict_type=dict_type, dict_label=label, dict_value=value, sort=seq[dict_type])


def seed_if_empty(db: Session) -> list:
    """逐表补齐基础数据，已有数据的表整表跳过（幂等）。返回本次写入的数据集名称。"""
    written = []

    if db.query(Role).count() == 0:
        db.add_all([Role(code=c, name=n, description=d) for c, n, d in ROLES])
        db.flush()
        written.append("角色")

    if db.query(Department).count() == 0:
        db.add_all([Department(name=n, leader=leader, phone=p, remark=r) for n, leader, p, r in DEPARTMENTS])
        db.flush()
        written.append("部门")

    if db.query(User).count() == 0:
        role_ids = {r.code: r.id for r in db.query(Role).all()}
        dept_ids = [d.id for d in db.query(Department).order_by(Department.id).all()]
        for username, real_name, mobile, dept_no, role_code in USERS:
            db.add(User(
                username=username,
                password_hash=DEFAULT_PASSWORD_HASH,
                real_name=real_name,
                mobile=mobile,
                department_id=dept_ids[dept_no - 1] if len(dept_ids) >= dept_no else None,
                role_id=role_ids.get(role_code),
                status=1,
            ))
        db.flush()
        written.append("账号")

    if db.query(SysDict).count() == 0:
        db.add_all(list(_dict_rows()))
        db.flush()
        written.append("数据字典")

    if written:
        db.commit()
    return written
