# -*- coding: utf-8 -*-
"""
API 集成测试：使用 SQLite 内存库验证完整业务闭环
运行: python integration_test.py
"""
import io
import os
import sys
import tempfile
from datetime import datetime, timedelta

# 覆盖数据库为 SQLite 临时文件库（:memory: 跨连接不共享）
_tmp_db = os.path.join(tempfile.gettempdir(), "hazard_itest.db")
if os.path.exists(_tmp_db):
    os.remove(_tmp_db)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db}"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles


# SQLite 仅支持 INTEGER 主键自增，BIGINT 在 SQLite 下编译为 INTEGER（仅测试环境）
@compiles(BigInteger, "sqlite")
def _bigint_as_integer_sqlite(type_, compiler, **kw):
    return "INTEGER"


from app.database import Base, engine, SessionLocal  # noqa: E402
from app import models  # noqa: E402
from app.core import security  # noqa: E402

Base.metadata.create_all(bind=engine)

# 种子数据：角色/部门/用户
db = SessionLocal()
roles = {
    "admin": models.Role(code="admin", name="系统管理员"),
    "manager": models.Role(code="manager", name="安全管理员"),
    "worker": models.Role(code="worker", name="员工"),
}
for r in roles.values():
    db.add(r)
db.flush()
dept = models.Department(name="安全管理部")
db.add(dept)
db.flush()
admin = models.User(username="admin", password_hash=security.hash_password("123456"),
                    real_name="系统管理员", role_id=roles["admin"].id, department_id=dept.id)
manager = models.User(username="wangwu", password_hash=security.hash_password("123456"),
                      real_name="王五", role_id=roles["manager"].id, department_id=dept.id)
worker = models.User(username="zhangsan", password_hash=security.hash_password("123456"),
                     real_name="张三", role_id=roles["worker"].id, department_id=dept.id)
db.add_all([admin, manager, worker])
db.commit()
db.close()

from app.main import app  # noqa: E402

client = TestClient(app)
ok = 0
fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [PASS] {name}")
    else:
        fail += 1
        print(f"  [FAIL] {name} {extra}")


def login(username):
    r = client.post("/api/auth/login", json={"username": username, "password": "123456"})
    return r.json()["data"]["token"]


print("== 1. 认证 ==")
t_admin = login("admin")
check("管理员登录", bool(t_admin))
r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t_admin}"})
check("获取当前用户", r.json()["data"]["real_name"] == "系统管理员")

print("== 2. 风险点管理 ==")
r = client.post("/api/risk-points", json={
    "code": "RP001", "name": "1号生产车间", "location": "A栋1层",
    "category": "生产车间", "risk_level": "橙", "manager": "张三",
}, headers={"Authorization": f"Bearer {t_admin}"})
check("新增风险点", r.json()["code"] == 0, r.text)
rp_id = r.json()["data"]["id"]

r = client.post("/api/danger-sources", json={
    "risk_point_id": rp_id, "name": "冲压机机械伤害", "source_type": "机械设备",
    "risk_level": "橙", "description": "存在机械伤害风险", "control_measures": "定期检修",
}, headers={"Authorization": f"Bearer {t_admin}"})
check("新增危险源", r.json()["code"] == 0)

r = client.get("/api/risk-points", headers={"Authorization": f"Bearer {t_admin}"})
check("风险点列表", r.json()["data"]["total"] >= 1)

# 二维码
r = client.get(f"/api/risk-points/{rp_id}/qrcode", headers={"Authorization": f"Bearer {t_admin}"})
check("生成二维码", r.status_code == 200 and r.headers["content-type"].startswith("image/png"))

print("== 3. 隐患全流程 ==")
t_worker = login("zhangsan")
r = client.post("/api/hazards", json={
    "title": "车间灭火器过期", "description": "压力表红区", "hazard_type": "消防安全",
    "risk_level": "一般", "risk_point_id": rp_id, "images": ["/static/images/a.jpg"],
}, headers={"Authorization": f"Bearer {t_worker}"})
check("员工上报隐患", r.json()["code"] == 0, r.text)
hazard_id = r.json()["data"]["id"]
check("隐患编号生成", r.json()["data"]["hazard_no"].startswith("YH"))
check("初始状态为待审核", r.json()["data"]["status"] == "待审核")

# 普通用户无法审核
r = client.post(f"/api/hazards/{hazard_id}/audit", json={"passed": True},
                headers={"Authorization": f"Bearer {t_worker}"})
check("员工无审核权限", r.json()["code"] == 1 or r.status_code == 403)

r = client.post(f"/api/hazards/{hazard_id}/audit", json={"passed": True, "remark": "属实"},
                headers={"Authorization": f"Bearer {t_admin}"})
check("管理员审核通过", r.json()["code"] == 0, r.text)

r = client.post(f"/api/hazards/{hazard_id}/assign", json={"rectify_user_id": 3, "remark": "张三整改"},
                headers={"Authorization": f"Bearer {t_admin}"})
check("分配整改", r.json()["code"] == 0, r.text)

r = client.post(f"/api/hazards/{hazard_id}/rectify-start", json={},
                headers={"Authorization": f"Bearer {t_worker}"})
check("开始整改", r.json()["code"] == 0, r.text)

r = client.post(f"/api/hazards/{hazard_id}/rectify-finish", json={"measures": "已更换灭火器"},
                headers={"Authorization": f"Bearer {t_worker}"})
check("提交整改完成", r.json()["code"] == 0, r.text)

r = client.post(f"/api/hazards/{hazard_id}/verify", json={"passed": True, "remark": "验收通过"},
                headers={"Authorization": f"Bearer {t_admin}"})
check("验收销号", r.json()["code"] == 0, r.text)

r = client.get(f"/api/hazards/{hazard_id}", headers={"Authorization": f"Bearer {t_admin}"})
check("状态已完成", r.json()["data"]["status"] == "已完成")
check("处理记录6条", len(r.json()["data"]["processes"]) == 6)

print("== 4. 巡检 ==")
r = client.post("/api/inspections/tasks", json={
    "title": "车间每日巡检", "risk_point_id": rp_id, "frequency": "每日",
    "assignee_id": 3, "plan_time": datetime.now().isoformat(),
}, headers={"Authorization": f"Bearer {t_admin}"})
check("制定巡检任务", r.json()["code"] == 0, r.text)
task_id = r.json()["data"]["id"]

r = client.post("/api/risk-points/scan", json={"qr_content": "RISK:RP001:1号生产车间", "check_result": "正常", "description": "无异常", "task_id": task_id},
                headers={"Authorization": f"Bearer {t_worker}"})
check("扫码巡检打卡", r.json()["code"] == 0, r.text)
check("打卡返回风险点", r.json()["data"]["risk_point"]["name"] == "1号生产车间")

r = client.get("/api/inspections/records", headers={"Authorization": f"Bearer {t_admin}"})
check("巡检记录查询", r.json()["data"]["total"] >= 1)

r = client.get("/api/inspections/mine/pending", headers={"Authorization": f"Bearer {t_worker}"})
check("我的待巡检任务", r.json()["code"] == 0)

print("== 5. AI 识别 ==")
from PIL import Image
from app.config import settings
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
test_img = settings.UPLOAD_DIR / "ai" / "itest.png"
test_img.parent.mkdir(parents=True, exist_ok=True)
Image.new("RGB", (300, 200), (200, 40, 40)).save(test_img)
with open(test_img, "rb") as f:
    r = client.post("/api/ai/recognize", files={"file": ("itest.png", f, "image/png")},
                    headers={"Authorization": f"Bearer {t_worker}"})
check("AI识别", r.json()["code"] == 0, r.text)
ai_id = r.json()["data"]["id"]
check("识别结果完整", all(r.json()["data"].get(k) for k in ["hazard_type", "risk_level", "description", "suggestion"]))

# AI 结果一键转隐患
r = client.post("/api/hazards", json={
    "title": "AI识别-电气线路裸露", "hazard_type": "电气安全",
    "risk_level": "一般", "ai_record_id": ai_id, "source": "AI识别",
}, headers={"Authorization": f"Bearer {t_worker}"})
check("AI识别一键转隐患", r.json()["code"] == 0, r.text)
r = client.get("/api/ai/records", headers={"Authorization": f"Bearer {t_admin}"})
converted = [x for x in r.json()["data"]["items"] if x["status"] == "已转为隐患"]
check("AI记录状态回写", len(converted) == 1)

print("== 6. 数据看板 ==")
r = client.get("/api/dashboard/summary", headers={"Authorization": f"Bearer {t_admin}"})
d = r.json()["data"]
check("看板-风险点数", d["risk_point_count"] >= 1)
check("看板-待办隐患", d["pending_hazard_count"] >= 0)
check("看板-整改率", isinstance(d["rectify_rate"], (int, float)))
r = client.get("/api/dashboard/trend", headers={"Authorization": f"Bearer {t_admin}"})
check("看板-7日趋势", len(r.json()["data"]) == 7)
r = client.get("/api/dashboard/risk-distribution", headers={"Authorization": f"Bearer {t_admin}"})
check("看板-风险分布", isinstance(r.json()["data"], dict))

print("== 7. 文件上传与导出 ==")
with open(test_img, "rb") as f:
    r = client.post("/api/files/image", files={"file": ("photo.jpg", f, "image/jpeg")},
                    headers={"Authorization": f"Bearer {t_worker}"})
check("图片上传", r.json()["code"] == 0, r.text)
check("返回可访问URL", r.json()["data"]["url"].startswith("/static/"))

r = client.get("/api/hazards/export/table", headers={"Authorization": f"Bearer {t_admin}"})
check("Excel导出", r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats"))

print("== 8. 用户与权限 ==")
r = client.get("/api/users", headers={"Authorization": f"Bearer {t_admin}"})
check("用户列表", r.json()["data"]["total"] >= 3)
r = client.post("/api/users", json={"username": "testuser", "password": "123456", "real_name": "测试用户", "role_id": 3},
                headers={"Authorization": f"Bearer {t_admin}"})
check("管理员创建用户", r.json()["code"] == 0, r.text)
r = client.post("/api/users", json={"username": "x1", "password": "123456"},
                headers={"Authorization": f"Bearer {t_worker}"})
check("员工无创建权限", r.json()["code"] != 0 or r.status_code == 403)

r = client.get("/api/system/dicts", headers={"Authorization": f"Bearer {t_admin}"})
check("字典列表", r.json()["code"] == 0)
r = client.post("/api/system/docs", params={"title": "测试文档", "category": "安全制度"},
                files={"file": ("test.docx", io.BytesIO(b"hello"), "application/octet-stream")},
                headers={"Authorization": f"Bearer {t_admin}"})
check("标化文档上传", r.json()["code"] == 0, r.text)
r = client.get("/api/system/logs", headers={"Authorization": f"Bearer {t_admin}"})
check("操作日志", r.json()["code"] == 0)

print("== 9. 微信登录 ==")
# 固定微信配置，避免开发机 .env 干扰断言
settings.WECHAT_APPID = ""
settings.WECHAT_SECRET = ""
settings.WECHAT_MOCK_LOGIN = False

r = client.post("/api/auth/wechat-login", json={"code": "itest_code_001"})
check("未配置微信密钥时拒绝登录", r.json()["code"] != 0, r.text)
r = client.post("/api/auth/wechat-login", json={})
check("缺少 code 被参数校验拦截", r.json()["code"] != 0, r.text)

# 开启本地联调开关后，openid 由服务端从 code 派生
settings.WECHAT_MOCK_LOGIN = True
r = client.post("/api/auth/wechat-login",
                json={"code": "itest_code_001", "openid": "hijack_admin_openid"})
check("mock 模式微信登录成功", r.json()["code"] == 0, r.text)
wx_user = r.json()["data"]["user"]
wx_token = r.json()["data"]["token"]
check("客户端直传 openid 不生效", wx_user.get("openid") != "hijack_admin_openid", str(wx_user))
check("微信登录自动注册为员工", (wx_user.get("role") or {}).get("code") == "worker", str(wx_user))

r = client.post("/api/auth/wechat-login", json={"code": "itest_code_001"})
check("同一 code 重复登录复用账号", r.json()["data"]["user"]["id"] == wx_user["id"], r.text)
r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {wx_token}"})
check("微信登录签发的 Token 可用", r.json()["data"]["id"] == wx_user["id"], r.text)
r = client.post("/api/auth/login", json={"username": wx_user["username"], "password": "123456"})
check("微信账号无法用默认弱口令登录", r.json()["code"] != 0, r.text)
settings.WECHAT_MOCK_LOGIN = False

print("== 10. 启动种子数据(幂等) ==")
from app.core.seed import seed_if_empty
_db = SessionLocal()
_before = (_db.query(models.Role).count(), _db.query(models.Department).count(), _db.query(models.User).count())
_written = seed_if_empty(_db)
_after = (_db.query(models.Role).count(), _db.query(models.Department).count(), _db.query(models.User).count())
check("已有角色/部门/账号不被重复写入", _before == _after, f"{_before} -> {_after}")
check("仅空表(数据字典)被补齐", _written == ["数据字典"], str(_written))
_db.close()

print(f"\n==== 集成测试结果: 通过 {ok} 项, 失败 {fail} 项 ====")
try:
    from app.database import engine
    engine.dispose()
except Exception:
    pass
if os.path.exists(_tmp_db):
    try:
        os.remove(_tmp_db)
    except PermissionError:
        pass
sys.exit(1 if fail else 0)
