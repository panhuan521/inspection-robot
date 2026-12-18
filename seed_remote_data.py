# -*- coding: utf-8 -*-
"""
巡检机器人 - 远程演示数据种子脚本
作用：通过公网 HTTP API (127.0.0.1:8000) 向空业务库写入一组合理、连贯的演示数据。
- 幂等：每步先 GET 列表判断唯一键（编码/账号/名称）是否已存在，存在则跳过。
- 健壮：每步检查响应 code==0，失败打印原因但不中断。
- 走真实状态流转：上报->审核->分配->开始整改->提交整改->验收销号。
"""
import json
import sys
import time
from datetime import datetime, timedelta

import requests

BASE = "http://127.0.0.1:8000/api"
USERNAME = "admin"
PASSWORD = "123456"

HEADERS = {"Content-Type": "application/json"}
s = requests.Session()

ok_count = 0
fail_count = 0


def log(msg):
    print(msg, flush=True)


def call(method, path, payload=None, params=None, msg=""):
    """通用 POST/PUT，自动判断响应 code。若 code!=0 打印原因。
    返回 data（可能是 dict 或 dict 含 total/items）。失败返回 None。"""
    global ok_count, fail_count
    url = BASE + path
    try:
        if method == "POST":
            r = s.post(url, json=payload, params=params, timeout=30)
        elif method == "PUT":
            r = s.put(url, json=payload, params=params, timeout=30)
        elif method == "GET":
            r = s.get(url, params=params, timeout=30)
        else:
            raise ValueError(method)
        j = r.json()
        if j.get("code") == 0:
            ok_count += 1
            return j.get("data")
        fail_count += 1
        log(f"  [!!] {method} {path} -> code={j.get('code')} msg={j.get('message')} {msg}")
        return None
    except Exception as e:
        fail_count += 1
        log(f"  [XX] {method} {path} 异常: {e} {msg}")
        return None


def get_list(path, params=None):
    """GET 列表接口，返回 items 列表；失败返回 []。"""
    url = BASE + path
    try:
        r = s.get(url, params=params, timeout=30)
        j = r.json()
        if j.get("code") == 0:
            d = j.get("data")
            if isinstance(d, dict):
                return d.get("items", [])
            if isinstance(d, list):
                return d
        return []
    except Exception:
        return []


# =====================================================================
# 1. 登录
# =====================================================================
def login():
    data = call("POST", "/auth/login", payload={"username": USERNAME, "password": PASSWORD}, msg="[login]")
    if not data or not data.get("token"):
        log("登录失败，脚本终止。")
        sys.exit(1)
    s.headers["Authorization"] = f"Bearer {data['token']}"
    log(f"登录成功: {data['user'].get('real_name')} (role={data['user']['role'].get('code')})")
    return data["user"]


# =====================================================================
# 2. 部门（补建，若已有则不重复）
# =====================================================================
def seed_departments():
    existing = get_list("/departments")
    exist_names = {d.get("name") for d in existing}
    plan = [
        {"name": "生产车间", "leader": "王建国", "phone": "13700000001", "remark": "一号、二号生产车间"},
        {"name": "动力设备部", "leader": "赵永强", "phone": "13700000002", "remark": "配电房、锅炉房等动力设备"},
        {"name": "仓储物流部", "leader": "孙立军", "phone": "13700000003", "remark": "原料仓库、危化品库"},
    ]
    dept_id = {}
    # 已有部门
    for d in existing:
        dept_id[d["name"]] = d["id"]
    for item in plan:
        if item["name"] in exist_names:
            log(f"  部门 {item['name']} 已存在(id={dept_id[item['name']]})，跳过")
            continue
        d = call("POST", "/departments", payload=item, msg=f"[dep {item['name']}]")
        if d and d.get("id"):
            dept_id[item["name"]] = d["id"]
            log(f"  新增部门 {item['name']} id={d['id']}")
        else:
            log(f"  !! 部门 {item['name']} 创建失败")
    return dept_id


# =====================================================================
# 3. 业务用户
# =====================================================================
def seed_users():
    # 角色编码->id（角色固定存在 admin/manager/inspector/worker）
    roles = get_list("/roles")
    role_id = {r["code"]: r["id"] for r in roles}

    existing = get_list("/users", {"page_size": 50})
    exist_uname = {u.get("username") for u in existing}
    dept_id = {d["name"]: d["id"] for d in get_list("/departments")}

    plan = [
        # 巡检员
        {"username": "lijian", "password": "123456", "real_name": "李建国",
         "mobile": "13800000101", "department_id": dept_id.get("生产车间"), "role_id": role_id.get("inspector")},
        # 部门经理（审核人）
        {"username": "wangfang", "password": "123456", "real_name": "王芳",
         "mobile": "13800000102", "department_id": dept_id.get("动力设备部"), "role_id": role_id.get("manager")},
        # 两名整改工人，分属不同部门
        {"username": "zhangwei", "password": "123456", "real_name": "张伟",
         "mobile": "13800000103", "department_id": dept_id.get("生产车间"), "role_id": role_id.get("worker")},
        {"username": "liuqiang", "password": "123456", "real_name": "刘强",
         "mobile": "13800000104", "department_id": dept_id.get("动力设备部"), "role_id": role_id.get("worker")},
    ]
    created = {}
    for u in plan:
        if u["username"] in exist_uname:
            log(f"  用户 {u['username']}({u['real_name']}) 已存在，跳过")
            for e in existing:
                if e["username"] == u["username"]:
                    created[u["real_name"]] = e["id"]
            continue
        c = call("POST", "/users", payload=u, msg=f"[user {u['username']}]")
        if c and c.get("id"):
            created[u["real_name"]] = c["id"]
            log(f"  新增用户 {u['real_name']}({u['username']}) id={c['id']}")
    return created, role_id


# =====================================================================
# 4. 风险点
# =====================================================================
def seed_risk_points(dept_id):
    existing = {rp["code"]: rp for rp in get_list("/risk-points/all")}
    plan = [
        {"code": "RP-001", "name": "一号车间配电房", "location": "一号车间东侧", "category": "电气设备",
         "risk_level": "红", "department_id": dept_id.get("动力设备部"), "manager": "王芳",
         "description": "负责一号车间全部电力分配，含高压配电柜、低压开关柜，分布密集、带电运行，属高危风险点。"},
        {"code": "RP-002", "name": "二号车间生产线", "location": "二号车间中部", "category": "机械加工",
         "risk_level": "橙", "department_id": dept_id.get("生产车间"), "manager": "李建国",
         "description": "数控机床、冲压设备、传动装置集中区域，存在机械伤害、切削液飞溅等风险。"},
        {"code": "RP-003", "name": "原料仓库", "location": "厂区北部库房", "category": "仓储库房",
         "risk_level": "黄", "department_id": dept_id.get("仓储物流部"), "manager": "孙立军",
         "description": "存放各类生产原料，堆垛较高，存在坍塌、消防通道堵塞等风险。"},
        {"code": "RP-004", "name": "危化品库", "location": "厂区东北角独立库房", "category": "危险化学品",
         "risk_level": "红", "department_id": dept_id.get("仓储物流部"), "manager": "孙立军",
         "description": "存放乙醇、硫酸等危险化学品，需专业防火防爆管理，属重大危险源。"},
        {"code": "RP-005", "name": "锅炉房", "location": "厂区西侧动力中心", "category": "特种设备",
         "risk_level": "橙", "department_id": dept_id.get("动力设备部"), "manager": "赵永强",
         "description": "蒸汽锅炉及天然气管道，压力容器、高温及燃爆风险。"},
        {"code": "RP-006", "name": "办公楼楼梯间", "location": "办公楼1-6层楼梯间", "category": "建筑消防",
         "risk_level": "蓝", "department_id": dept_id.get("安全管理部"), "manager": "王芳",
         "description": "疏散通道、应急照明、消防栓集中区域，火灾时人员疏散关键路径。"},
        {"code": "RP-007", "name": "污水处理站", "location": "厂区东南角", "category": "环保设施",
         "risk_level": "黄", "department_id": dept_id.get("动力设备部"), "manager": "赵永强",
         "description": "污水池、加药间，存在有限空间作业、中毒窒息和腐蚀风险。"},
    ]
    rp_id = {}
    for p in plan:
        if p["code"] in existing:
            log(f"  风险点 {p['code']} 已存在(id={existing[p['code']]['id']})，跳过")
            rp_id[p["name"]] = existing[p["code"]]["id"]
            continue
        d = call("POST", "/risk-points", payload=p, msg=f"[riskpoint {p['code']}]")
        if d and d.get("id"):
            rp_id[p["name"]] = d["id"]
            log(f"  新增风险点 {p['name']}({p['code']}) id={d['id']}")
    return rp_id


# =====================================================================
# 5. 危险源
# =====================================================================
def seed_danger_sources(rp_id):
    existing = get_list("/danger-sources")
    exist_keys = {(ds["risk_point_id"], ds["name"]) for ds in existing}
    plan = [
        # (风险点名, 危险源名, 类型, 等级, 描述, 管控措施)
        ("一号车间配电房", "高压配电柜", "电气设备", "红",
         "供电量大、带电作业频繁，易引发触电和电气火灾。",
         "张贴危险警示标识，操作前拉闸验电，佩戴绝缘防护用品，定期检测漏电保护。" ),
        ("一号车间配电房", "低压开关柜", "电气设备", "橙",
         "接线端子老化，短路可能引发火灾。",
         "每周红外测温，及时紧固端子，保持柜内清洁干燥。"),
        ("二号车间生产线", "数控机床传动装置", "机械加工", "橙",
         "传动皮带、齿轮外露，易卷入衣物造成机械伤害。",
         "加装防护罩，员工不戴手套操作，定期检查防护罩完好性。"),
        ("二号车间生产线", "切削液储液箱", "机械加工", "黄",
         "切削液泄漏造成地面湿滑，易滑倒。",
         "设置接油盘，及时清理地面，定期更替切削液。"),
        ("原料仓库", "高堆垛货物", "仓储物流", "黄",
         "货物堆垛过高、倾斜，存在坍塌砸伤风险。",
         "控制堆垛高度不超过三米，设置防倾倒支架，装车时轻拿轻放。"),
        ("危化品库", "乙醇储罐", "危险化学品", "红",
         "乙醇易燃易爆，泄漏遇火源极易燃烧爆炸。",
         "专库存放、专人双锁管理，静电接地，禁火禁烟，配备灭火器和消防沙。"),
        ("危化品库", "硫酸存放区", "危险化学品", "红",
         "硫酸强腐蚀，泄漏接触皮肤会造成化学灼伤。",
         "防腐托盘收集，穿防酸服、戴橡胶手套和护目镜，设置洗眼器。"),
        ("锅炉房", "蒸汽锅炉本体", "特种设备", "橙",
         "承压运行，超压或缺水可能引发爆炸。",
         "持证操作，定期检验压力表和安全阀，严格执行操作规程。"),
        ("锅炉房", "天然气管道", "特种设备", "橙",
         "天然气泄漏遇明火可能爆燃。",
         "安装可燃气体检测报警装置，定期巡检检漏，管道静电跨接。"),
        ("办公楼楼梯间", "疏散通道与应急照明", "建筑消防", "蓝",
         "物品堆放、灯具故障会阻碍紧急疏散。",
         "保持通道畅通，每月检查应急照明和疏散指示完好性。"),
        ("污水处理站", "污水池有限空间", "环保设施", "黄",
         "池内缺氧或含硫化氢等有毒气体，进入有中毒窒息风险。",
         "作业前办理有限空间审批，先通风、检测合格后戴防护进入，专人监护。"),
    ]
    src_id = {}
    for (rpname, dsname, stype, lvl, desc, measure) in plan:
        rid = rp_id.get(rpname)
        if not rid:
            continue
        if (rid, dsname) in exist_keys:
            log(f"  危险源 {dsname} 已存在，跳过")
            continue
        d = call("POST", "/danger-sources",
                 payload={"risk_point_id": rid, "name": dsname, "source_type": stype,
                          "risk_level": lvl, "description": desc, "control_measures": measure},
                 msg=f"[dangersource {dsname}]")
        if d and d.get("id"):
            src_id[f"{rpname}|{dsname}"] = d["id"]
            log(f"  新增危险源 {dsname} id={d['id']}")
        else:
            log(f"  !! 危险源 {dsname} 创建失败")
    return src_id


# =====================================================================
# 6. 隐患（走完整状态流转）+ 巡检 + AI记录
# =====================================================================
def _exists_hazard_by_title(title):
    for it in get_list("/hazards", {"keyword": title, "page_size": 50}):
        if it.get("title") == title:
            return it
    return None


def create_hazard(title, htype, risk_level, rp_name, ds_key, source,
                  desc, anchor_user_ids, report_user_id):
    """上报隐患(待审核)。返回 hazard dict 或 None。"""
    rp_id = anchor_user_ids["rp_id"].get(rp_name)
    if not rp_id:
        log(f"  跳过隐患[{title}]：风险点 {rp_name} 不存在")
        return None
    danger_source_id = None
    if ds_key:
        danger_source_id = anchor_user_ids["src_id"].get(ds_key)
    payload = {
        "title": title,
        "description": desc,
        "hazard_type": htype,
        "risk_level": risk_level,
        "risk_point_id": rp_id,
        "danger_source_id": danger_source_id,
        "source": source,
        "images": [],
    }
    d = call("POST", "/hazards", payload=payload, msg=f"[hazard {title}]")
    if d and d.get("id"):
        log(f"  上报隐患[{title}] id={d['id']} no={d.get('hazard_no')} status=待审核")
    else:
        log(f"  !! 隐患[{title}] 上报失败")
    return d


def audit_hazard(hid, title, passed=True, risk_level=None, remark=None):
    d = call("POST", f"/hazards/{hid}/audit",
             payload={"passed": passed, "remark": remark or ("审核通过" if passed else "审核不通过"),
                      "risk_level": risk_level},
             msg=f"[audit {title}]")
    if d:
        log(f"  审核[{title}] id={hid} -> {'通过' if passed else '驳回'}")
    return d


def assign_hazard(hid, title, rectify_user_id, deadline, remark=None):
    d = call("POST", f"/hazards/{hid}/assign",
             payload={"rectify_user_id": rectify_user_id, "rectify_deadline": deadline,
                      "remark": remark or f"分配整改给负责人(ID:{rectify_user_id})"},
             msg=f"[assign {title}]")
    if d:
        log(f"  分配整改[{title}] id={hid} rectify_user={rectify_user_id}")
    return d


def rectify_start(hid, title, remark=None):
    d = call("POST", f"/hazards/{hid}/rectify-start", payload={"remark": remark or "开始整改"},
             msg=f"[rectify-start {title}]")
    if d:
        log(f"  开始整改[{title}] id={hid}")
    return d


def rectify_finish(hid, title, measures, remark=None):
    d = call("POST", f"/hazards/{hid}/rectify-finish",
             payload={"measures": measures, "images": [], "remark": remark or "整改完成"},
             msg=f"[rectify-finish {title}]")
    if d:
        log(f"  提交整改[{title}] id={hid}")
    return d


def verify_hazard(hid, title, passed=True, remark=None):
    d = call("POST", f"/hazards/{hid}/verify",
             payload={"passed": passed, "remark": remark or ("验收通过，隐患销号" if passed else "验收不通过")},
             msg=f"[verify {title}]")
    if d:
        log(f"  验收[{title}] id={hid} -> {'通过销号' if passed else '退回'}")
    return d


def seed_hazards(users, role_id, rp_id, src_id):
    worker_id = users.get("张伟")
    worker2_id = users.get("刘强")
    admin_id = None  # 上报人用 admin 的 id：脚本登录用户即是 admin
    # 用于上报人：此处用 admin 作为上报人更接近真实（巡检员账号也能上报）
    admin_id = 1  # admin id 固定为 1

    # 用 ids 传递
    ctx = {"rp_id": rp_id, "src_id": src_id, "users": users}

    def _flow(title, htype, risk_level, rp_name, ds_key, source, desc,
              report_user, final_status, rectify_user=None, deadline_days=7,
              measures="已按整改要求落实完成，经现场复核达到安全标准。", verify_pass=True):
        """创建一条隐患并走到 final_status。"""
        hid = create_hazard(title, htype, risk_level, rp_name, ds_key, source, desc,
                            ctx, report_user or admin_id)
        if not hid:
            return None

        # 待审核 -> 审核
        if final_status in ("待整改", "整改中", "待验收", "已完成"):
            audit_hazard(hid["id"], title, passed=True, risk_level=risk_level)
        # 分配整改（待整改+负责人）
        if final_status in ("待整改", "整改中", "待验收", "已完成") and rectify_user:
            deadline = (datetime.now() + timedelta(days=deadline_days)).strftime("%Y-%m-%dT%H:%M:%S")
            assign_hazard(hid["id"], title, rectify_user, deadline)
        # 开始整改（整改中）
        if final_status in ("整改中", "待验收", "已完成"):
            rectify_start(hid["id"], title)
        # 提交整改（待验收）
        if final_status in ("待验收", "已完成"):
            rectify_finish(hid["id"], title, measures)
        # 验收（已完成）
        if final_status == "已完成":
            verify_hazard(hid["id"], title, passed=True)
        if final_status == "已驳回":
            audit_hazard(hid["id"], title, passed=False, remark="描述信息不完整，请补充现场照片后重新提交")
        return hid

    # —— 待审核（2条）——
    _flow("一号车间配电房柜门未上锁", "电气设备", "较大", "一号车间配电房", "一号车间配电房|低压开关柜",
          "随手拍", "巡检发现低压开关柜柜门未上锁，带电部位外露，存在触电风险。", admin_id, "待审核")
    _flow("二号车间数控机床接地线脱落", "机械加工制动", "较大", "二号车间生产线", "二号车间生产线|数控机床传动装置",
          "巡检", "设备巡检发现数控机身接地线脱落，金属外壳带电，触电机率升高。", admin_id, "待审核")

    # —— 已驳回（1条）——
    _flow("原料仓库建议新增照明设备", "电气设备", "低", "原料仓库", None,
          "随手拍", "仓库部分区域光线偏暗，建议加装照明（非紧急隐患，暂不立项）。", admin_id, "已驳回")

    # —— 待整改（已审核+已分配负责人，未开始）——
    _flow("办公楼楼梯间疏散指示牌亮度不足", "建筑消防", "一般", "办公楼楼梯间", "办公楼楼梯间|疏散通道与应急照明",
          "后台录入", "多楼层疏散指示牌老化，夜间亮度不足，影响紧急疏散指引。", admin_id, "待整改",
          rectify_user=worker_id, deadline_days=7)
    _flow("原料仓库消防通道堆放杂物", "仓储消防", "一般", "原料仓库", "原料仓库|高堆垛货物",
          "巡检", "消防通道被临时货物占用，影响火灾时疏散和消防车进入。", admin_id, "待整改",
          rectify_user=worker_id, deadline_days=5)

    # —— 整改中（2条）——
    _flow("锅炉房天然气管道阀门轻微渗漏", "特种设备", "较大", "锅炉房", "锅炉房|天然气管道",
          "AI识别", "用气安全监测发现阀门接口轻微渗漏，需更换密封垫。", admin_id, "整改中",
          rectify_user=worker2_id, deadline_days=3,
          measures="已停用该支路，更换密封垫并重新进行气密性检测。")
    _flow("污水处理站污水池盖板缺失", "环保设施", "一般", "污水处理站", "污水处理站|污水池有限空间",
          "随手拍", "污水池人行通道处盖板缺失，人员有坠入风险。", admin_id, "整改中",
          rectify_user=worker_id, deadline_days=3,
          measures="已采购同规格盖板，正在安装固定处理中。")

    # —— 待验收（2条）——
    _flow("危化品库乙醇储罐区灭火器压力不足", "危险化学品", "较大", "危化品库", "危化品库|乙醇储罐",
          "AI识别", "灭火器压力表指针位于红区，无法正常喷射。", admin_id, "待验收",
          rectify_user=worker2_id, deadline_days=2,
          measures="已更换全新4kg干粉灭火器两具，并重新定点摆放。")
    _flow("一号车间配电房电缆沟积尘过多", "电气设备", "一般", "一号车间配电房", None,
          "巡检", "电缆沟内积尘较多，存在粉尘引燃电气火灾隐患。", admin_id, "待验收",
          rectify_user=worker2_id, deadline_days=2,
          measures="已断电清理电缆沟积尘，加装防尘盖板。")

    # —— 已完成（3条，走完整闭环）——
    _flow("办公楼楼梯间应急照明灯故障", "建筑消防", "一般", "办公楼楼梯间", "办公楼楼梯间|疏散通道与应急照明",
          "AI识别", "二楼应急照明灯不亮，夜间断电时无法正常疏散照度。", admin_id, "已完成",
          rectify_user=worker_id, deadline_days=7,
          measures="已更换同规格应急照明灯具并测试正常。")
    _flow("危化品库硫酸区地面防腐层破损", "危险化学品", "较大", "危化品库", "危化品库|硫酸存放区",
          "巡检", "地面防腐层开裂，硫酸洒落会腐蚀混凝土并可能污染环境。", admin_id, "已完成",
          rectify_user=worker2_id, deadline_days=7,
          measures="已重新涂刷耐酸防腐涂料，并铺设防腐托盘。")
    _flow("一号车间配电房漏电保护器作废", "电气设备", "较大", "一号车间配电房", "一号车间配电房|高压配电柜",
          "随手拍", "某回路漏电保护器动作失灵，无法提供有效漏电保护。", admin_id, "已完成",
          rectify_user=worker2_id, deadline_days=7,
          measures="已更换合格漏电保护器并做跳闸试验通过。")

    return


# =====================================================================
# 7. 巡检任务 + 巡检记录
# =====================================================================
def seed_inspections(users, rp_id):
    inspector_id = users.get("李建国")
    # 已有的巡检任务
    exist_tasks = {t["title"] for t in get_list("/inspections/tasks", {"page_size": 50})}
    task_plan = [
        {"title": "一号车间配电房每日巡检", "risk_point_id": rp_id["一号车间配电房"], "frequency": "每日",
         "assignee_id": inspector_id, "remark": "重点检查柜门、温升、漏电保护。"},
        {"title": "危化品库出入库安全巡查", "risk_point_id": rp_id["危化品库"], "frequency": "每周",
         "assignee_id": inspector_id, "remark": "检查双人双锁、泄漏、消防器材。"},
        {"title": "锅炉房燃气安全月度检查", "risk_point_id": rp_id["锅炉房"], "frequency": "每月",
         "assignee_id": inspector_id, "remark": "检查管道、报警器、压力表。"},
        {"title": "原料仓库堆垛与消防巡查", "risk_point_id": rp_id["原料仓库"], "frequency": "每周",
         "assignee_id": inspector_id, "remark": "检查堆垛高度、消防通道。"},
    ]
    task_id_by_rp = {}
    for t in task_plan:
        if t["title"] in exist_tasks:
            log(f"  巡检任务 {t['title']} 已存在，跳过")
            for e in get_list("/inspections/tasks", {"keyword": t["title"]}):
                if e["title"] == t["title"]:
                    task_id_by_rp[t["risk_point_id"]] = e["id"]
            continue
        d = call("POST", "/inspections/tasks", payload=t, msg=f"[task {t['title']}]")
        if d and d.get("id"):
            task_id_by_rp[t["risk_point_id"]] = d["id"]
            log(f"  新增巡检任务 {t['title']} id={d['id']} (待巡检)")
        else:
            log(f"  !! 巡检任务 {t['title']} 创建失败")

    # 巡检记录：为已建任务加上几条打卡/记录（使 today_inspection_count>0），并补多点位记录
    exist_records = get_list("/inspections/records", {"page_size": 100})
    have_rp = {r["risk_point_id"] for r in exist_records}
    record_plan = [
        ("一号车间配电房", "正常", "配电柜运行正常，温升在允许范围内，无异常声响。"),
        ("二号车间生产线", "存在隐患", "数控机床接地线松动，已同步上报隐患。"),
        ("危化品库", "正常", "双人双锁执行到位，泄漏报警器正常，台账记录完整。"),
        ("锅炉房", "异常", "可燃气体报警器报警指示灯亮起，已安排排查。"),
        ("原料仓库", "正常", "堆垛整齐，消防通道畅通。"),
        ("办公楼楼梯间", "正常", "应急照明、疏散指示牌正常，无杂物堆放。"),
    ]
    for (rpname, result, desc) in record_plan:
        rid = rp_id.get(rpname)
        if not rid:
            continue
        if rid in have_rp:
            log(f"  巡检记录 风险点[{rpname}] 已存在，跳过")
            continue
        task_id = task_id_by_rp.get(rid)
        # 巡检记录用 query 参数
        d = call("POST", "/inspections/records",
                 params={"risk_point_id": rid, "task_id": task_id, "check_result": result, "description": desc},
                 msg=f"[record {rpname}]")
        if d and d.get("id"):
            log(f"  新增巡检记录 风险点[{rpname}] result={result} id={d['id']}")
        else:
            log(f"  !! 巡检记录 风险点[{rpname}] 创建失败")


# =====================================================================
# 8. 汇总
# =====================================================================
def summarize():
    log("\n================ 数据汇总 ================")
    s = call("GET", "/dashboard/summary", msg="[dashboard summary]")
    if s:
        for k, v in s.items():
            log(f"  {k}: {v}")
    st = call("GET", "/hazards/stats", msg="[hazard stats]")
    if st:
        log("  隐患状态分布: " + json.dumps(st, ensure_ascii=False))
    for label, path in [
        ("风险点", "/risk-points/all"),
        ("危险源", "/danger-sources"),
    ]:
        lst = get_list(path)
        d = call("GET", "/dashboard/summary")  # 已获取
    rp = get_list("/risk-points/all")
    ds = get_list("/danger-sources")
    hz = get_list("/hazards", {"page_size": 100})
    us = get_list("/users", {"page_size": 50})
    rk = get_list("/inspections/records", {"page_size": 100})
    ts = get_list("/inspections/tasks", {"page_size": 50})
    log(f"  风险点总数: {len(rp)}  危险源总数: {len(ds)}  隐患总数: {len(hz)}")
    log(f"  用户数: {len(us)}  巡检记录数: {len(rk)}  巡检任务数: {len(ts)}")
    log(f"  成功操作次数: {ok_count}  失败操作次数: {fail_count}")


# =====================================================================
def main():
    admin = login()
    log("--- 建部门 ---")
    dept_id = seed_departments()
    log("--- 建用户 ---")
    users, role_id = seed_users()
    log("--- 建风险点 ---")
    rp_id = seed_risk_points(dept_id)
    if not rp_id:
        log("未创建任何风险点，检查后端日志。")
    log("--- 建危险源 ---")
    src_id = seed_danger_sources(rp_id)
    log("--- 建隐患(含状态流转) ---")
    seed_hazards(users, role_id, rp_id, src_id)
    log("--- 建巡检任务&记录 ---")
    seed_inspections(users, rp_id)
    log("--- 汇总 ---")
    summarize()


if __name__ == "__main__":
    main()