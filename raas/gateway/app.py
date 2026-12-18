"""巡检机器人 RaaS 网关：面向中小企业的巡检即服务交易平台原型。

商业闭环：租户注册 -> 选套餐下单 -> 模拟支付 -> 派单(驱动仿真巡检) ->
任务完成自动取数生成租户报告 -> 按次计费账单。
仿真执行层复用 robot_sim 监控 console (:8080)。
"""
import json
import sqlite3
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

CONSOLE = "http://127.0.0.1:8080"
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "raas.db"
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="巡检机器人 RaaS 网关")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS tenants(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, contact TEXT,
        scene TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS plans(
        id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT,
        scene TEXT, visits_per_month INTEGER, unit_price REAL, desc TEXT);
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT UNIQUE, tenant_id INTEGER,
        plan_id INTEGER, scene TEXT, visits INTEGER, unit_price REAL, amount REAL,
        status TEXT DEFAULT 'pending_pay', mission_id TEXT, report TEXT,
        created_at TEXT, paid_at TEXT, dispatched_at TEXT, delivered_at TEXT);
    CREATE TABLE IF NOT EXISTS bills(
        id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, tenant_id INTEGER,
        period TEXT, visits_used INTEGER, amount REAL, status TEXT DEFAULT 'settled',
        created_at TEXT);
    """)
    if conn.execute("SELECT COUNT(*) c FROM plans").fetchone()["c"] == 0:
        conn.executemany("INSERT INTO plans(code,name,scene,visits_per_month,unit_price,desc) VALUES(?,?,?,?,?,?)", [
            ("PLN-DPF-4", "配电房月度套餐", "配电房", 4, 800.0, "每月 4 次全自主巡检：指针表/数码表/指示灯/红外测温，报告自动回传"),
            ("PLN-GL-2", "管廊周度套餐", "管廊", 8, 1200.0, "每周 2 次巡检，含温度热点与指示灯状态核查"),
            ("PLN-CUSTOM", "按次单买", "自定义", 1, 1500.0, "单次巡检服务，适合临时核查与验收场景"),
        ])
    if conn.execute("SELECT COUNT(*) c FROM tenants").fetchone()["c"] == 0:
        conn.executemany("INSERT INTO tenants(name,contact,scene,created_at) VALUES(?,?,?,?)", [
            ("星辉精密制造", "李工 138****2211", "配电房", now_str()),
            ("绿洲物流园区", "王经理 139****8802", "管廊", now_str()),
        ])
    conn.commit()
    conn.close()


def console_get(path):
    with urllib.request.urlopen(CONSOLE + path, timeout=8) as r:
        return json.loads(r.read().decode())


def console_post(path, body=None):
    req = urllib.request.Request(CONSOLE + path, data=json.dumps(body or {}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode())


def next_no(conn, prefix):
    n = conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"] + 1
    return f"{prefix}{datetime.now().strftime('%Y%m%d')}-{n:03d}"


@app.get("/", response_class=HTMLResponse)
def portal():
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/api/plans")
def api_plans():
    conn = db()
    rows = conn.execute("SELECT * FROM plans ORDER BY id").fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/tenants")
def api_tenants():
    conn = db()
    rows = conn.execute("SELECT * FROM tenants ORDER BY id").fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.post("/api/tenants")
async def api_tenant_create(request: Request):
    body = await request.json()
    conn = db()
    cur = conn.execute("INSERT INTO tenants(name,contact,scene,created_at) VALUES(?,?,?,?)",
                       (body.get("name", "未命名企业"), body.get("contact", ""), body.get("scene", "配电房"), now_str()))
    conn.commit()
    tid = cur.lastrowid
    conn.close()
    return {"ok": True, "id": tid}


@app.post("/api/orders")
async def api_order_create(request: Request):
    body = await request.json()
    conn = db()
    plan = conn.execute("SELECT * FROM plans WHERE id=?", (body.get("plan_id", 1),)).fetchone()
    visits = int(body.get("visits") or plan["visits_per_month"])
    amount = round(visits * plan["unit_price"], 2)
    no = next_no(conn, "RO")
    cur = conn.execute(
        "INSERT INTO orders(no,tenant_id,plan_id,scene,visits,unit_price,amount,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (no, body.get("tenant_id", 1), plan["id"], plan["scene"], visits, plan["unit_price"], amount, "pending_pay", now_str()))
    conn.commit()
    oid = cur.lastrowid
    conn.close()
    return {"ok": True, "id": oid, "no": no, "amount": amount}


@app.post("/api/orders/{order_id}/pay")
def api_order_pay(order_id: int):
    conn = db()
    conn.execute("UPDATE orders SET status='paid', paid_at=? WHERE id=? AND status='pending_pay'", (now_str(), order_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/orders/{order_id}/dispatch")
def api_order_dispatch(order_id: int):
    conn = db()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    if order is None:
        return JSONResponse({"ok": False, "error": "not found"}, status_code=404)
    if order["status"] not in ("paid", "delivered"):
        return JSONResponse({"ok": False, "error": f"状态 {order['status']} 不可派单"}, status_code=409)
    threading.Thread(target=run_service, args=(order_id,), daemon=True).start()
    return {"ok": True, "message": "已派单，机器人开始执行巡检服务"}


def run_service(order_id: int):
    conn = db()
    conn.execute("UPDATE orders SET status='dispatched', dispatched_at=? WHERE id=?", (now_str(), order_id))
    conn.commit()
    conn.close()
    try:
        prev_id = None
        ms = console_get("/api/missions?limit=1")["items"]
        if ms:
            prev_id = ms[0]["id"]
        console_post("/api/mission/start")
    except Exception:
        mark_failed(order_id, "仿真控制台不可达")
        return
    deadline = time.time() + 900
    mission_id = None
    while time.time() < deadline:
        time.sleep(5)
        try:
            missions = console_get("/api/missions?limit=1")["items"]
        except Exception:
            continue
        if missions and missions[0]["id"] != prev_id:
            mission_id = missions[0]["id"]
            if missions[0].get("status") == "completed":
                break
    if mission_id is None:
        mark_failed(order_id, "未检测到新巡检任务")
        return
    time.sleep(3)
    conn = db()
    conn.execute("UPDATE orders SET status='running', mission_id=? WHERE id=?", (mission_id, order_id))
    conn.commit()
    conn.close()
    try:
        records = console_get(f"/api/records?mission_id={mission_id}&limit=100")["items"]
        alerts = [a for a in console_get("/api/alerts?limit=50")["items"] if a.get("mission_id") == mission_id]
    except Exception as e:
        mark_failed(order_id, f"取数失败: {e}")
        return
    report = build_report(order_id, mission_id, records, alerts)
    conn = db()
    conn.execute("UPDATE orders SET status='delivered', report=?, delivered_at=? WHERE id=?",
                 (json.dumps(report, ensure_ascii=False), now_str(), order_id))
    conn.execute("INSERT INTO bills(order_id,tenant_id,period,visits_used,amount,status,created_at) VALUES(?,?,?,?,?,?,?)",
                 (order_id, report["tenant_id"], datetime.now().strftime("%Y-%m"), 1,
                  report["unit_price"], "settled", now_str()))
    conn.commit()
    conn.close()


def mark_failed(order_id: int, reason: str):
    conn = db()
    conn.execute("UPDATE orders SET status='failed', report=? WHERE id=?",
                 (json.dumps({"error": reason}, ensure_ascii=False), order_id))
    conn.commit()
    conn.close()


def build_report(order_id: int, mission_id: str, records: list, alerts: list):
    conn = db()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    tenant = conn.execute("SELECT * FROM tenants WHERE id=?", (order["tenant_id"],)).fetchone()
    conn.close()
    points = {}
    for r in records:
        p = points.setdefault(r["point_name"], {"area": r["area"], "items": []})
        p["items"].append({"item": r["item_name"], "value": r["value_text"], "unit": r["unit"],
                           "status": r["status"], "detail": r["detail"], "confidence": r["confidence"]})
    abnormal = [r for r in records if r["status"] != "normal"]
    return {
        "report_no": f"RP{mission_id}",
        "order_no": order["no"],
        "tenant_id": tenant["id"],
        "tenant": tenant["name"],
        "scene": order["scene"],
        "mission_id": mission_id,
        "inspected_at": records[0]["ts"] if records else now_str(),
        "unit_price": order["unit_price"],
        "summary": {
            "points": len(points),
            "items": len(records),
            "abnormal_items": len(abnormal),
            "alerts": len(alerts),
            "conclusion": "发现异常，已生成处置工单" if abnormal else "全部巡检项正常",
        },
        "points": points,
        "alerts": [{"point": a["point_name"], "title": a["title"], "level": a["level"],
                    "workorder": a.get("workorder_no")} for a in alerts],
    }


@app.get("/api/orders")
def api_orders(tenant_id: int = 0):
    conn = db()
    if tenant_id:
        rows = conn.execute("SELECT * FROM orders WHERE tenant_id=? ORDER BY id DESC", (tenant_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/orders/{order_id}/report")
def api_order_report(order_id: int):
    conn = db()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    if order is None or not order["report"]:
        return JSONResponse({"ok": False, "error": "报告未生成"}, status_code=404)
    return json.loads(order["report"])


@app.get("/api/bills")
def api_bills(tenant_id: int = 0):
    conn = db()
    if tenant_id:
        rows = conn.execute("SELECT * FROM bills WHERE tenant_id=? ORDER BY id DESC", (tenant_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM bills ORDER BY id DESC").fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/stats")
def api_stats():
    conn = db()
    tenants = conn.execute("SELECT COUNT(*) c FROM tenants").fetchone()["c"]
    orders = conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"]
    gmv = conn.execute("SELECT COALESCE(SUM(amount),0) s FROM orders WHERE status!='pending_pay'").fetchone()["s"]
    delivered = conn.execute("SELECT COUNT(*) c FROM orders WHERE status='delivered'").fetchone()["c"]
    visits = conn.execute("SELECT COALESCE(SUM(visits_used),0) s FROM bills").fetchone()["s"]
    conn.close()
    return {"tenants": tenants, "orders": orders, "gmv": gmv, "delivered": delivered, "visits": visits}


app.mount("/static", StaticFiles(directory=STATIC), name="static")
init_db()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8090)
