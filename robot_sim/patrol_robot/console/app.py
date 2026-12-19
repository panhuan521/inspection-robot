#!/usr/bin/env python3
"""巡检机器人 · 巡检监控大屏后端 (FastAPI + ROS 2 桥接 + SQLite)。

运行（需先 source ROS 环境）:
  python3 console/app.py  ->  http://<server>:8080
"""
import csv
import io
import json
import math
import os
import sqlite3
import threading
import time
from datetime import datetime

import cv2
import numpy as np
import rclpy
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse, Response,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import OccupancyGrid, Odometry, Path
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import CompressedImage, Image, LaserScan
from std_msgs.msg import String

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SNAP_DIR = os.path.join(os.path.dirname(BASE_DIR), "data", "snapshots")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(SNAP_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "patrol.db")

# ------------------------------------------------------------------ shared state
LOCK = threading.Lock()
STATE = {
    "map_meta": None,           # dict(width,height,resolution,origin)
    "map_img": None,            # png bytes
    "robot": {"x": 0.0, "y": 0.0, "yaw": 0.0, "source": "odom"},
    "path": [],
    "scan": [],
    "mission": {},
    "camera_jpeg": None,
    "thermal_jpeg": None,
    "camera_ts": 0.0,
    "thermal_ts": 0.0,
    "ros_ready": False,
    "camera_fps": 0.0,
    "thermal_fps": 0.0,
}


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ database
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS missions(
        id TEXT PRIMARY KEY, robot TEXT, started_at TEXT, ended_at TEXT, status TEXT,
        total_points INTEGER DEFAULT 0, done INTEGER DEFAULT 0, normal INTEGER DEFAULT 0,
        alarm INTEGER DEFAULT 0, alerts INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS records(
        id INTEGER PRIMARY KEY AUTOINCREMENT, mission_id TEXT, ts TEXT, point_id TEXT,
        point_name TEXT, area TEXT, item TEXT, item_name TEXT, value_text TEXT, unit TEXT,
        status TEXT, detail TEXT, confidence REAL, snapshot TEXT, extra TEXT);
    CREATE TABLE IF NOT EXISTS alerts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, mission_id TEXT, record_id INTEGER,
        point_id TEXT, point_name TEXT, level TEXT, title TEXT, detail TEXT, snapshot TEXT,
        status TEXT DEFAULT 'open', workorder_no TEXT);
    CREATE TABLE IF NOT EXISTS workorders(
        id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT UNIQUE, alert_id INTEGER, mission_id TEXT,
        point_id TEXT, point_name TEXT, title TEXT, detail TEXT, priority TEXT,
        status TEXT DEFAULT 'pending', created_at TEXT, updated_at TEXT, handler TEXT, remark TEXT);
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, mission_id TEXT, event TEXT);
    """)
    conn.commit()
    conn.close()


def next_workorder_no(conn):
    day = datetime.now().strftime("%Y%m%d")
    row = conn.execute("SELECT COUNT(*) AS c FROM workorders WHERE no LIKE ?", (f"WO{day}-%",)).fetchone()
    return f"WO{day}-{row['c'] + 1:03d}"


# ------------------------------------------------------------------ ROS bridge
class ConsoleNode(Node):
    def __init__(self):
        super().__init__("patrol_console_bridge")
        self.set_parameters([rclpy.parameter.Parameter("use_sim_time", rclpy.Parameter.Type.BOOL, True)])
        latched = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                             durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
        sensor_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)

        self.create_subscription(OccupancyGrid, "/map", self.map_cb, latched)
        self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self.amcl_cb, 10)
        self.create_subscription(Odometry, "/odom", self.odom_cb, 10)
        self.create_subscription(Path, "/plan", self.path_cb, 10)
        self.create_subscription(LaserScan, "/scan", self.scan_cb, sensor_qos)
        self.create_subscription(CompressedImage, "/camera/image_compressed", self.cam_cb, sensor_qos)
        self.create_subscription(CompressedImage, "/thermal/image_compressed", self.ther_cb, 2)
        self.create_subscription(String, "/mission/status", self.mission_cb, 10)
        self.cmd_pub = self.create_publisher(String, "/mission/command", 10)
        self._last_cam_t = 0.0
        self._last_ther_t = 0.0
        self._cam_count = 0
        self._ther_count = 0
        with LOCK:
            STATE["ros_ready"] = True
        self.get_logger().info("console ROS bridge ready")

    def send_command(self, cmd):
        msg = String()
        msg.data = json.dumps({"cmd": cmd})
        self.cmd_pub.publish(msg)

    # ---- map
    def map_cb(self, msg: OccupancyGrid):
        w, h, res = msg.info.width, msg.info.height, msg.info.resolution
        data = np.array(msg.data, dtype=np.int16).reshape(h, w)
        img = np.zeros((h, w, 3), dtype=np.uint8)
        img[:, :] = (26, 18, 12)                       # unknown  (BGR dark)
        free = (data >= 0) & (data <= 25)
        occ = data >= 65
        img[free] = (78, 58, 40)                       # free
        img[occ] = (240, 220, 200)                     # occupied
        ok, buf = cv2.imencode(".png", img)
        with LOCK:
            STATE["map_meta"] = {"width": int(w), "height": int(h), "resolution": float(res),
                                 "origin": {"x": float(msg.info.origin.position.x),
                                            "y": float(msg.info.origin.position.y),
                                            "yaw": 0.0},
                                 "frame_id": msg.header.frame_id}
            STATE["map_img"] = buf.tobytes()

    def amcl_cb(self, msg: PoseWithCovarianceStamped):
        p = msg.pose.pose
        yaw = math.atan2(2 * (p.orientation.w * p.orientation.z + p.orientation.x * p.orientation.y),
                         1 - 2 * (p.orientation.y ** 2 + p.orientation.z ** 2))
        with LOCK:
            if STATE["robot"]["source"] != "amcl":
                STATE["robot"] = {"x": p.position.x, "y": p.position.y, "yaw": yaw, "source": "amcl"}
            else:
                STATE["robot"]["x"] = p.position.x
                STATE["robot"]["y"] = p.position.y
                STATE["robot"]["yaw"] = yaw

    def odom_cb(self, msg: Odometry):
        with LOCK:
            if STATE["robot"]["source"] == "odom":
                p = msg.pose.pose
                yaw = math.atan2(2 * (p.orientation.w * p.orientation.z + p.orientation.x * p.orientation.y),
                                 1 - 2 * (p.orientation.y ** 2 + p.orientation.z ** 2))
                # odom frame == map frame here (map origin = robot spawn)
                STATE["robot"] = {"x": p.position.x, "y": p.position.y, "yaw": yaw, "source": "odom"}

    def path_cb(self, msg: Path):
        pts = [[round(ps.pose.position.x, 3), round(ps.pose.position.y, 3)] for ps in msg.poses]
        with LOCK:
            STATE["path"] = pts

    def scan_cb(self, msg: LaserScan):
        with LOCK:
            rx, ry, ryaw = STATE["robot"]["x"], STATE["robot"]["y"], STATE["robot"]["yaw"]
        pts = []
        ang = msg.angle_min
        for r in msg.ranges:
            if math.isfinite(r) and msg.range_min < r < 6.0:
                px = rx + r * math.cos(ryaw + ang)
                py = ry + r * math.sin(ryaw + ang)
                pts.append([round(px, 2), round(py, 2)])
            ang += msg.angle_increment
        with LOCK:
            STATE["scan"] = pts

    def _to_jpeg(self, msg, min_std):
        try:
            arr = np.frombuffer(bytes(msg.data), dtype=np.uint8).reshape(msg.height, msg.width, 3)
        except Exception:
            return None
        if float(arr.std()) < min_std:
            return None
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return buf.tobytes() if ok else None

    def _accept_jpeg(self, msg, min_std):
        """源端已编码 JPEG：解码做空帧校验后直接复用字节，避免重复编码。"""
        raw = bytes(msg.data)
        try:
            arr = np.frombuffer(raw, dtype=np.uint8)
            bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if bgr is None:
                return None
        except Exception:
            return None
        if float(bgr.std()) < min_std:
            return None
        return raw

    def cam_cb(self, msg: Image):
        jpg = self._accept_jpeg(msg, 14.0)
        if jpg is None:
            return
        now = time.time()
        self._cam_count += 1
        with LOCK:
            STATE["camera_jpeg"] = jpg
            STATE["camera_ts"] = now
            if now - self._last_cam_t > 1.0:
                STATE["camera_fps"] = round((self._cam_count - getattr(self, "_cam_mark", 0)) / max(1e-3, now - self._last_cam_t), 1)
                self._last_cam_t = now
                self._cam_mark = self._cam_count

    def ther_cb(self, msg: Image):
        # 热成像为伪彩图，画面较均匀时标准差会很低，阈值放到 0.5 避免整帧被丢弃
        jpg = self._accept_jpeg(msg, 0.5)
        if jpg is None:
            return
        now = time.time()
        self._ther_count += 1
        with LOCK:
            STATE["thermal_jpeg"] = jpg
            STATE["thermal_ts"] = now
            if now - self._last_ther_t > 1.0:
                STATE["thermal_fps"] = round((self._ther_count - getattr(self, "_ther_mark", 0)) / max(1e-3, now - self._last_ther_t), 1)
                self._last_ther_t = now
                self._ther_mark = self._ther_count

    def mission_cb(self, msg: String):
        try:
            data = json.loads(msg.data)
        except Exception:
            return
        with LOCK:
            STATE["mission"] = data


ROS_NODE = None
ROS_EXECUTOR = None


def ros_thread_main():
    global ROS_NODE, ROS_EXECUTOR
    rclpy.init()
    ROS_NODE = ConsoleNode()
    ROS_EXECUTOR = rclpy.executors.MultiThreadedExecutor(num_threads=2)
    ROS_EXECUTOR.add_node(ROS_NODE)
    try:
        ROS_EXECUTOR.spin()
    except Exception:
        pass


# ------------------------------------------------------------------ FastAPI
app = FastAPI(title="巡检机器人 巡检监控平台")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
app.mount("/snapshots", StaticFiles(directory=SNAP_DIR), name="snapshots")


@app.on_event("startup")
def on_startup():
    init_db()
    threading.Thread(target=ros_thread_main, daemon=True).start()


@app.get("/")
async def index():
    return FileResponse(os.path.join(BASE_DIR, "static", "index.html"),
                        headers={"Cache-Control": "no-store"})


@app.get("/api/state")
async def api_state():
    with LOCK:
        mission = STATE["mission"]
        robot = dict(STATE["robot"])
        path = STATE["path"]
        scan = STATE["scan"]
        cam_ok = STATE["camera_jpeg"] is not None and time.time() - STATE["camera_ts"] < 8.0
        ther_ok = STATE["thermal_jpeg"] is not None and time.time() - STATE["thermal_ts"] < 8.0
        ros_ready = STATE["ros_ready"]
        cam_fps = STATE["camera_fps"]
        ther_fps = STATE["thermal_fps"]
    return {
        "ts": now_str(),
        "ros_ready": ros_ready,
        "mission": mission,
        "robot": robot,
        "path": path,
        "scan": scan,
        "camera_ok": cam_ok,
        "thermal_ok": ther_ok,
        "camera_fps": cam_fps,
        "thermal_fps": ther_fps,
    }


@app.get("/api/map/meta")
async def api_map_meta():
    with LOCK:
        meta = STATE["map_meta"]
    if meta is None:
        return JSONResponse({"ready": False})
    return {"ready": True, **meta}


@app.get("/api/map/image.png")
async def api_map_image():
    with LOCK:
        img = STATE["map_img"]
    if img is None:
        return Response(status_code=404)
    return Response(content=img, media_type="image/png", headers={"Cache-Control": "no-store"})


def _mjpeg(getter):
    def gen():
        last = None
        while True:
            with LOCK:
                jpg = getter()
            if jpg is not None and jpg is not last:
                last = jpg
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " +
                       str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
            time.sleep(0.08)
    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


@app.get("/api/stream/camera")
def stream_camera():
    return _mjpeg(lambda: STATE["camera_jpeg"])


@app.get("/api/stream/thermal")
def stream_thermal():
    return _mjpeg(lambda: STATE["thermal_jpeg"])


@app.get("/api/frame/camera.jpg")
async def api_frame_camera():
    with LOCK:
        jpg = STATE["camera_jpeg"]
        ts = STATE["camera_ts"]
    if jpg is None or time.time() - ts > 8.0:
        return Response(status_code=503, headers={"Cache-Control": "no-store"})
    return Response(content=jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/frame/thermal.jpg")
async def api_frame_thermal():
    with LOCK:
        jpg = STATE["thermal_jpeg"]
        ts = STATE["thermal_ts"]
    if jpg is None or time.time() - ts > 8.0:
        return Response(status_code=503, headers={"Cache-Control": "no-store"})
    return Response(content=jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/mission/start")
def api_mission_start():
    if ROS_NODE is not None:
        ROS_NODE.send_command("start")
    return {"ok": True}


@app.post("/api/mission/stop")
def api_mission_stop():
    if ROS_NODE is not None:
        ROS_NODE.send_command("stop")
    return {"ok": True}


@app.post("/api/mission/start_record")
async def api_mission_start_record(request: Request):
    body = await request.json()
    conn = db()
    conn.execute("INSERT OR REPLACE INTO missions(id, robot, started_at, status, total_points) VALUES(?,?,?,?,?)",
                 (body["mission_id"], body.get("robot", ""), now_str(), "running", body.get("total_points", 0)))
    conn.execute("INSERT INTO events(ts, mission_id, event) VALUES(?,?,?)",
                 (now_str(), body["mission_id"], "任务开始，规划巡检路线"))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/mission/end")
async def api_mission_end(request: Request):
    body = await request.json()
    conn = db()
    stats = body.get("stats", {})
    conn.execute("UPDATE missions SET ended_at=?, status=?, done=?, normal=?, alarm=?, alerts=? WHERE id=?",
                 (now_str(), body.get("status", "completed"), stats.get("done", 0), stats.get("normal", 0),
                  stats.get("alarm", 0), body.get("alerts", 0), body.get("mission_id")))
    conn.execute("INSERT INTO events(ts, mission_id, event) VALUES(?,?,?)",
                 (now_str(), body.get("mission_id"), "任务结束: " + body.get("status", "")))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/inspection")
async def api_inspection(request: Request):
    body = await request.json()
    mission_id = body.get("mission_id")
    conn = db()
    alerts_created = []
    workorders_created = []
    ts = body.get("ts") or now_str()
    for it in body.get("items", []):
        status = it.get("status", "normal")
        snap = it.get("snapshot", "")
        cur = conn.execute(
            """INSERT INTO records(mission_id, ts, point_id, point_name, area, item, item_name, value_text,
               unit, status, detail, confidence, snapshot, extra) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (mission_id, ts, body.get("point_id"), body.get("point_name"), body.get("area", ""),
             it.get("item", ""), it.get("item_name", ""), str(it.get("value_text", "")), it.get("unit", ""),
             status, it.get("detail", ""), it.get("confidence", 0.0), snap,
             json.dumps(it.get("extra", {}), ensure_ascii=False)))
        record_id = cur.lastrowid
        if status in ("alarm", "error"):
            title = f"{body.get('point_name', '')} · {it.get('item_name', '')}{'异常' if status == 'alarm' else '识别失败'}"
            detail = it.get("detail", "")
            level = "high" if status == "alarm" else "medium"
            wo_no = next_workorder_no(conn)
            acur = conn.execute(
                """INSERT INTO alerts(ts, mission_id, record_id, point_id, point_name, level, title, detail,
                   snapshot, status, workorder_no) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (ts, mission_id, record_id, body.get("point_id"), body.get("point_name"), level, title,
                 detail, snap, "open", wo_no))
            alert_id = acur.lastrowid
            conn.execute(
                """INSERT INTO workorders(no, alert_id, mission_id, point_id, point_name, title, detail,
                   priority, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (wo_no, alert_id, mission_id, body.get("point_id"), body.get("point_name"),
                 f"处置隐患：{title}", detail, "紧急" if level == "high" else "一般", "pending", ts, ts))
            alerts_created.append({"id": alert_id, "title": title, "workorder_no": wo_no})
            workorders_created.append(wo_no)
    if mission_id:
        conn.execute("""UPDATE missions SET done = (SELECT COUNT(DISTINCT point_id) FROM records WHERE mission_id=?),
                        normal = (SELECT COUNT(DISTINCT point_id) FROM records WHERE mission_id=? AND status='normal' AND point_id NOT IN (SELECT DISTINCT point_id FROM records WHERE mission_id=? AND status!='normal')),
                        alarm = (SELECT COUNT(DISTINCT point_id) FROM records WHERE mission_id=? AND status!='normal'),
                        alerts = (SELECT COUNT(*) FROM alerts WHERE mission_id=?) WHERE id=?""",
                     (mission_id, mission_id, mission_id, mission_id, mission_id, mission_id))
    conn.commit()
    conn.close()
    return {"ok": True, "alerts_created": alerts_created, "workorders": workorders_created}


@app.get("/api/records")
async def api_records(limit: int = 100, mission_id: str = ""):
    conn = db()
    if mission_id:
        rows = conn.execute("SELECT * FROM records WHERE mission_id=? ORDER BY id DESC LIMIT ?", (mission_id, limit)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM records ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/alerts")
async def api_alerts(limit: int = 50):
    conn = db()
    rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/workorders")
async def api_workorders(limit: int = 50):
    conn = db()
    rows = conn.execute("SELECT * FROM workorders ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.post("/api/workorders/{wo_id}/resolve")
async def api_workorder_resolve(wo_id: int, request: Request):
    body = await request.json() if request.headers.get("content-length", "0") != "0" else {}
    conn = db()
    wo = conn.execute("SELECT * FROM workorders WHERE id=?", (wo_id,)).fetchone()
    if wo is None:
        conn.close()
        return JSONResponse({"ok": False, "error": "not found"}, status_code=404)
    conn.execute("UPDATE workorders SET status='done', updated_at=?, handler=?, remark=? WHERE id=?",
                 (now_str(), body.get("handler", "值班员"), body.get("remark", "已现场复核并处置"), wo_id))
    conn.execute("UPDATE alerts SET status='resolved' WHERE id=?", (wo["alert_id"],))
    conn.execute("INSERT INTO events(ts, mission_id, event) VALUES(?,?,?)",
                 (now_str(), wo["mission_id"], f"工单 {wo['no']} 已完成处置并复核销号"))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/missions")
async def api_missions(limit: int = 20):
    conn = db()
    rows = conn.execute("SELECT * FROM missions ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/events")
async def api_events(limit: int = 30):
    conn = db()
    rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return {"items": [dict(r) for r in rows]}


@app.post("/api/event")
async def api_event(request: Request):
    """任务编排节点上报运行事件（到点、识别完成、回充、续巡等），用于大屏事件时间线。"""
    body = await request.json()
    conn = db()
    conn.execute("INSERT INTO events(ts, mission_id, event) VALUES(?,?,?)",
                 (now_str(), body.get("mission_id", ""), body.get("event", "")))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/report")
def api_report(mission_id: str = ""):
    conn = db()
    if not mission_id:
        row = conn.execute("SELECT id FROM missions ORDER BY started_at DESC LIMIT 1").fetchone()
        mission_id = row["id"] if row else ""
    mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
    records = conn.execute("SELECT * FROM records WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    alerts = conn.execute("SELECT * FROM alerts WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    workorders = conn.execute("SELECT * FROM workorders WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    events = conn.execute("SELECT * FROM events WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    conn.close()
    return {
        "mission": dict(mission) if mission else None,
        "records": [dict(r) for r in records],
        "alerts": [dict(a) for a in alerts],
        "workorders": [dict(w) for w in workorders],
        "events": [dict(e) for e in events],
        "generated_at": now_str(),
    }


def _csv_response(header, rows, filename):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    data = "\ufeff" + buf.getvalue()          # BOM 便于 Excel 正确识别中文
    return Response(content=data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/export/records.csv")
def api_export_records(mission_id: str = ""):
    conn = db()
    if mission_id:
        rows = conn.execute("SELECT * FROM records WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM records ORDER BY id ASC").fetchall()
    conn.close()
    header = ["时间", "任务编号", "点位", "名称", "区域", "巡检项", "识别结果", "单位", "判定", "说明", "置信度"]
    out = [[r["ts"], r["mission_id"], r["point_id"], r["point_name"], r["area"], r["item_name"],
            r["value_text"], r["unit"], "正常" if r["status"] == "normal" else "异常", r["detail"], r["confidence"]] for r in rows]
    return _csv_response(header, out, "patrol_records.csv")


@app.get("/api/export/alerts.csv")
def api_export_alerts(mission_id: str = ""):
    conn = db()
    if mission_id:
        rows = conn.execute("SELECT * FROM alerts WHERE mission_id=? ORDER BY id ASC", (mission_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM alerts ORDER BY id ASC").fetchall()
    conn.close()
    header = ["时间", "任务编号", "工单号", "点位", "告警标题", "详情", "状态"]
    out = [[r["ts"], r["mission_id"], r["workorder_no"], r["point_name"], r["title"], r["detail"],
            "已闭环" if r["status"] == "resolved" else "待处置"] for r in rows]
    return _csv_response(header, out, "patrol_alerts.csv")


@app.get("/missions", response_class=HTMLResponse)
def missions_page():
    conn = db()
    rows = conn.execute("SELECT * FROM missions ORDER BY started_at DESC LIMIT 50").fetchall()
    conn.close()
    body = []
    for m in rows:
        st = {"completed": "已完成", "stopped": "已停止", "running": "进行中"}.get(m["status"], m["status"])
        body.append(f"""<tr><td>{m['id']}</td><td>{m['robot']}</td><td>{m['started_at']}</td><td>{m['ended_at'] or '--'}</td>
        <td>{st}</td><td>{m['done']}/{m['total_points']}</td><td>{m['normal']}</td>
        <td style="color:#d93025">{m['alarm']}</td><td>{m['alerts']}</td>
        <td><a href="/report?mission_id={m['id']}">查看报告</a></td></tr>""")
    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>巡检机器人 · 历史巡检任务</title>
    <style>body{{font-family:"Noto Sans CJK SC","Microsoft YaHei",sans-serif;margin:32px auto;max-width:1080px;color:#1f2937}}
    table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{border:1px solid #e5e7eb;padding:7px 8px;text-align:left}}
    th{{background:#f3f4f6}} a{{color:#1a73e8}} .sub{{color:#6b7280;margin-bottom:16px}}</style></head><body>
    <h1>巡检机器人 · 历史巡检任务</h1>
    <div class="sub">共 {len(rows)} 条任务记录（最近 50 条） ｜ <a href="/">返回监控大屏</a></div>
    <table><tr><th>任务编号</th><th>机器人</th><th>开始</th><th>结束</th><th>状态</th><th>点位</th><th>正常</th><th>异常</th><th>告警</th><th>报告</th></tr>
    {''.join(body) or '<tr><td colspan="10">暂无任务</td></tr>'}</table></body></html>"""
    return HTMLResponse(html)


@app.get("/report", response_class=HTMLResponse)
def report_page(mission_id: str = ""):
    data = api_report(mission_id)
    m = data["mission"] or {}
    rows = []
    for r in data["records"]:
        color = "#d93025" if r["status"] != "normal" else "#188038"
        rows.append(f"""<tr><td>{r['point_id']}</td><td>{r['point_name']}</td><td>{r['item_name']}</td>
        <td>{r['value_text']} {r['unit'] or ''}</td><td style="color:{color};font-weight:600">{'正常' if r['status']=='normal' else '异常'}</td>
        <td>{r['detail']}</td><td>{r['confidence']}</td></tr>""")
    ev_rows = []
    for e in data.get("events", []):
        ev_rows.append(f"""<tr><td style="white-space:nowrap">{e['ts']}</td><td>{e['event']}</td></tr>""")
    alert_rows = []
    for a in data["alerts"]:
        alert_rows.append(f"""<tr><td>{a['workorder_no']}</td><td>{a['point_name']}</td><td>{a['title']}</td>
        <td>{a['detail']}</td><td>{'已闭环' if a['status']=='resolved' else '待处置'}</td></tr>""")
    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>巡检机器人 · 巡检报告</title>
    <style>
    body{{font-family:"Noto Sans CJK SC","Microsoft YaHei",sans-serif;margin:32px auto;max-width:1080px;color:#1f2937}}
    h1{{font-size:24px;margin-bottom:4px}} .sub{{color:#6b7280;margin-bottom:20px}}
    .cards{{display:flex;gap:12px;margin:16px 0}} .card{{flex:1;border:1px solid #e5e7eb;border-radius:8px;padding:12px}}
    .card b{{font-size:22px;display:block}} table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}}
    th,td{{border:1px solid #e5e7eb;padding:7px 8px;text-align:left}} th{{background:#f3f4f6}}
    h2{{font-size:17px;margin-top:26px}} @media print{{button{{display:none}}}}
    </style></head><body>
    <h1>巡检机器人 · 机器狗自主巡检报告</h1>
    <div class="sub">任务编号：{m.get('id','--')} ｜ 机器人：{m.get('robot','巡检机器人-01')} ｜ 开始：{m.get('started_at','--')} ｜ 结束：{m.get('ended_at','--')} ｜ 生成：{data['generated_at']}</div>
    <div class="cards">
      <div class="card"><span>巡检点位</span><b>{m.get('done', 0)}/{m.get('total_points', 0)}</b></div>
      <div class="card"><span>正常点位</span><b style="color:#188038">{m.get('normal', 0)}</b></div>
      <div class="card"><span>异常点位</span><b style="color:#d93025">{m.get('alarm', 0)}</b></div>
      <div class="card"><span>生成告警 / 工单</span><b>{m.get('alerts', 0)}</b></div>
    </div>
    <h2>一、巡检明细</h2>
    <table><tr><th>点位</th><th>名称</th><th>巡检项</th><th>识别结果</th><th>判定</th><th>说明</th><th>置信度</th></tr>
    {''.join(rows) or '<tr><td colspan="7">暂无记录</td></tr>'}</table>
    <h2>二、异常告警与工单</h2>
    <table><tr><th>工单号</th><th>点位</th><th>告警</th><th>详情</th><th>状态</th></tr>
    {''.join(alert_rows) or '<tr><td colspan="5">本次巡检未发现异常</td></tr>'}</table>
    <h2>三、巡检事件时间线</h2>
    <table><tr><th>时间</th><th>事件</th></tr>
    {''.join(ev_rows) or '<tr><td colspan="2">暂无事件</td></tr>'}</table>
    <p style="margin-top:18px">
      <button onclick="window.print()" style="padding:8px 16px;border:1px solid #d1d5db;border-radius:6px;background:#f9fafb;cursor:pointer">打印 / 另存为 PDF</button>
      <a href="/api/export/records.csv?mission_id={m.get('id','')}" style="margin-left:12px">导出巡检记录 CSV</a>
      <a href="/api/export/alerts.csv?mission_id={m.get('id','')}" style="margin-left:12px">导出告警工单 CSV</a>
      <a href="/missions" style="margin-left:12px">历史任务列表</a>
    </p>
    <p style="margin-top:26px;color:#6b7280;font-size:12px">本报告由巡检机器人巡检管理平台自动生成（仿真环境：Gazebo + Nav2 + SLAM Toolbox）。</p>
    </body></html>"""
    return HTMLResponse(html)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
