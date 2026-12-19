#!/usr/bin/env python3
"""巡检机器人 视觉识别节点。

订阅 /camera/image_compressed，提供巡检识别服务（话题式请求/应答）：
  /patrol/inspect_request  (std_msgs/String JSON)  ->  /patrol/inspect_result (std_msgs/String JSON)

支持识别项：
  * pointer_meter     指针式仪表读数（Hough 圆检测 + 红色指针角度解算）
  * digital_meter     数字式仪表读数（7 段数码管 OCR）
  * indicator_lights  指示灯状态识别（HSV 颜色分割 + 圆形度筛选）
  * thermal           红外热成像测温（RGB 热源映射 + 铁红伪彩，同时发布 /thermal/image_compressed）

相机画面由 virtual_camera_node（CPU 光栅化虚拟相机）发布；本节点保留帧标准差判定，
丢弃异常空帧。识别请求在独立工作线程处理，避免等待新帧阻塞 executor。
"""
import json
import math
import os
import queue
import threading
import time
from datetime import datetime

import cv2
import numpy as np
import rclpy
import yaml

from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image
from std_msgs.msg import String

try:
    from PIL import Image as PILImage, ImageDraw, ImageFont
except Exception:
    PILImage = ImageDraw = ImageFont = None

SEG_MAP = {
    0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc",
    5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg",
}
SEG_SAMPLES = {
    "a": (0.50, 0.08), "b": (0.88, 0.27), "c": (0.88, 0.73), "d": (0.50, 0.92),
    "e": (0.12, 0.73), "f": (0.12, 0.27), "g": (0.50, 0.50),
}
COLOR_NAMES = {"red": "红", "green": "绿", "yellow": "黄"}
_FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
_FONT_CACHE = {}


def _load_font(size):
    if size not in _FONT_CACHE:
        font = None
        for path in _FONT_CANDIDATES:
            if os.path.exists(path):
                try:
                    font = ImageFont.truetype(path, size)
                    break
                except Exception:
                    continue
        if font is None:
            font = ImageFont.load_default()
        _FONT_CACHE[size] = font
    return _FONT_CACHE[size]


def draw_label(bgr, text, org, color, size=20):
    """在抓拍图上绘制中文标注，PIL 不可用时回退到 OpenCV ASCII 文本。"""
    if PILImage is not None:
        try:
            pil = PILImage.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            draw = ImageDraw.Draw(pil)
            font = _load_font(size)
            rgb = (int(color[2]), int(color[1]), int(color[0]))
            x, y = int(org[0]), int(org[1])
            draw.text((x, y), str(text), font=font, fill=rgb, anchor="ls",
                      stroke_width=2, stroke_fill=(8, 8, 8))
            bgr[:] = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
            return
        except Exception:
            pass
    ascii_text = "".join(ch for ch in str(text) if ord(ch) < 128).strip()
    cv2.putText(bgr, ascii_text, org, cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def normalize_baseline(bgr):
    """识别阈值基于 640x480 标定，高分辨率画面先缩放到基线再做识别。"""
    h, w = bgr.shape[:2]
    if w == 640 and h == 480:
        return bgr
    interp = cv2.INTER_AREA if w > 640 else cv2.INTER_LINEAR
    return cv2.resize(bgr, (640, 480), interpolation=interp)


class VisionNode(Node):
    def __init__(self):
        super().__init__("vision_node")
        pkg = get_package_share_directory("patrol_sim")
        self.declare_parameter("mission_file", os.path.join(pkg, "config", "mission.yaml"))
        self.declare_parameter("vision_file", os.path.join(pkg, "config", "vision.yaml"))
        self.declare_parameter("snapshot_dir", os.path.expanduser("~/patrol_robot/data/snapshots"))

        with open(self.get_parameter("mission_file").value, "r", encoding="utf-8") as fh:
            self.mission = yaml.safe_load(fh)["mission"]
        with open(self.get_parameter("vision_file").value, "r", encoding="utf-8") as fh:
            self.vcfg = yaml.safe_load(fh)["vision"]
        self.points = {p["id"]: p for p in self.mission["points"]}
        self.snap_dir = os.path.expanduser(self.get_parameter("snapshot_dir").value)
        os.makedirs(self.snap_dir, exist_ok=True)

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
        self.create_subscription(CompressedImage, "/camera/image_compressed", self.image_cb, qos)
        self.create_subscription(String, "/patrol/inspect_request", self.request_cb, 10)
        self.result_pub = self.create_publisher(String, "/patrol/inspect_result", 10)
        self.thermal_pub = self.create_publisher(CompressedImage, "/thermal/image_compressed", 2)

        self.latest_bgr = None
        self.latest_seq = 0
        self.valid_seq = 0
        self.frame_std = 0.0
        self.valid_frames = 0
        self.total_frames = 0
        self.last_thermal_pub = 0.0
        # 识别请求在独立工作线程中处理（等待新帧不能阻塞 executor）
        self.req_queue = queue.Queue()
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()
        self.get_logger().info("vision_node started, points: %s" % list(self.points.keys()))

    # ------------------------------------------------------------------ frames
    def image_cb(self, msg: Image):
        self.total_frames += 1
        try:
            arr = np.frombuffer(bytes(msg.data), dtype=np.uint8)
            bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if bgr is None:
                return
        except Exception:
            return
        std = float(bgr.std())
        self.frame_std = std
        self.latest_seq += 1
        if std < 14.0:          # 空帧（软件渲染偶发背景帧）
            return
        self.latest_bgr = bgr
        self.valid_seq = self.latest_seq
        self.valid_frames += 1
        # thermal preview stream (~5 Hz, every other camera frame)
        now = time.time()
        if now - self.last_thermal_pub > 0.15:
            self.last_thermal_pub = now
            self.publish_thermal_view(bgr)

    def wait_fresh_frame(self, start_valid_seq, timeout=10.0):
        """在工作线程中等待一帧新的有效图像（由 executor 线程更新 latest_bgr）。"""
        t0 = time.time()
        while rclpy.ok() and time.time() - t0 < timeout:
            if self.valid_seq > start_valid_seq and self.latest_bgr is not None:
                return self.latest_bgr.copy()
            time.sleep(0.05)
        return self.latest_bgr.copy() if self.latest_bgr is not None else None

    # ------------------------------------------------------------------ thermal
    def temp_map(self, bgr):
        b = bgr[:, :, 0].astype(np.float32)
        g = bgr[:, :, 1].astype(np.float32)
        r = bgr[:, :, 2].astype(np.float32)
        base = float(self.vcfg["thermal"]["base_temp"])
        gain = float(self.vcfg["thermal"]["heat_gain"])
        # 热源强度用“相对亮度”表示（对整体明暗变化不敏感），再按标定系数换算温度：
        #   heat = clip((R - (G+B)/2) / max(luma, 40) * 130, 0, 255)
        diff = np.clip(r - 0.5 * (g + b), 0.0, 255.0)
        luma = np.clip((r + g + b) / 3.0, 40.0, 255.0)
        heat = np.clip(diff / luma * 142.0, 0.0, 255.0)
        temp = base + gain * heat
        return temp

    def temp_to_color(self, temp):
        """温度场 -> 铁红伪彩。

        测温数值仍由 temp_map 的物理映射给出（base_temp + heat_gain*heat），
        这里仅做显示端的自适应拉伸（2%~99.5% 分位），使画面在无明显热源时
        也能呈现热像对比度，出现热斑时热斑自然饱和到白热。
        """
        sample = temp[::6, ::6]
        lo = float(np.percentile(sample, 2.0))
        hi = float(np.percentile(sample, 99.5))
        if hi - lo < 6.0:
            hi = lo + 6.0
        u8 = np.clip((temp - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)
        color = cv2.applyColorMap(u8, cv2.COLORMAP_INFERNO)
        # 冷区抬底：无热源区域呈现深蓝底色而非纯黑，贴近真实热像仪观感
        color[u8 < 64] = (46, 22, 8)  # BGR 深蓝
        return color

    def publish_thermal_view(self, bgr):
        temp = self.temp_map(bgr)
        color = self.temp_to_color(temp)
        ok, buf = cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            return
        msg = CompressedImage()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "thermal_link"
        msg.format = "jpeg"
        msg.data = buf.tobytes()
        self.thermal_pub.publish(msg)

    # ------------------------------------------------------------------ request handling
    def request_cb(self, msg: String):
        try:
            req = json.loads(msg.data)
        except Exception as exc:
            self.get_logger().error(f"bad request json: {exc}")
            return
        self.req_queue.put(req)

    def _worker_loop(self):
        while rclpy.ok():
            try:
                req = self.req_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.handle_request(req)
            except Exception as exc:  # 单次识别异常不应导致工作线程退出
                self.get_logger().error(f"inspect failed: {exc}")
                self.publish_result({"request_id": req.get("request_id", ""), "point_id": req.get("point_id", ""),
                                     "ok": False, "error": str(exc)})

    def handle_request(self, req):
        point_id = req.get("point_id", "")
        request_id = req.get("request_id", "")
        point = self.points.get(point_id)
        if point is None:
            self.publish_result({"request_id": request_id, "point_id": point_id, "ok": False,
                                 "error": "unknown point"})
            return
        start_seq = self.valid_seq
        frame = self.wait_fresh_frame(start_seq, timeout=14.0)
        if frame is None:
            self.publish_result({"request_id": request_id, "point_id": point_id, "ok": False,
                                 "error": "no valid camera frame"})
            return

        ts = datetime.now()
        stamp = ts.strftime("%Y%m%d_%H%M%S")
        items = []
        for task in point.get("tasks", []):
            spec = point.get(task, {})
            if task == "pointer_meter":
                item, annotated = self.inspect_pointer(frame, spec)
            elif task == "digital_meter":
                item, annotated = self.inspect_digital(frame, spec)
            elif task == "indicator_lights":
                item, annotated = self.inspect_lights(frame, spec)
            elif task == "thermal":
                item, annotated = self.inspect_thermal(frame, spec)
            else:
                continue
            fname = f"{point_id}_{task}_{stamp}.jpg"
            cv2.imwrite(os.path.join(self.snap_dir, fname), annotated, [cv2.IMWRITE_JPEG_QUALITY, 90])
            item["item"] = task
            item["snapshot"] = fname
            items.append(item)

        overall = "normal"
        if any(it.get("status") != "normal" for it in items):
            overall = "alarm"
        result = {
            "request_id": request_id,
            "point_id": point_id,
            "point_name": point.get("name", point_id),
            "area": point.get("area", ""),
            "ok": True,
            "overall": overall,
            "ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "items": items,
        }
        self.publish_result(result)

    def publish_result(self, result):
        out = String()
        out.data = json.dumps(result, ensure_ascii=False)
        self.result_pub.publish(out)

    # ------------------------------------------------------------------ pointer meter
    def inspect_pointer(self, bgr, spec):
        bgr = normalize_baseline(bgr)
        cfg = self.vcfg["pointer_meter"]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 1.2)
        h, w = gray.shape
        # 表盘检测：优先用“深色表圈”的外接圆（表圈是低亮度闭合环，外接圆给出
        # 准确的圆心与半径）；Hough 圆检测在表盘偏出画面/对比度下降时容易偏圆心，
        # 只作为兜底。
        dial = None
        dark = ((gray < 80).astype(np.uint8)) * 255
        dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        cnts, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best = None
        for cnt in cnts:
            area = cv2.contourArea(cnt)
            if area < 800 or area > 40000:
                continue
            (cx, cy), r = cv2.minEnclosingCircle(cnt)
            cx, cy, r = int(cx), int(cy), int(r)
            if r < 24 or r > 95 or cx - r < 0 or cy - r < 0 or cx + r >= w or cy + r >= h:
                continue
            if area / (math.pi * r * r) < 0.55:      # 轮廓需接近圆环/圆盘
                continue
            mask = np.zeros_like(gray)
            cv2.circle(mask, (cx, cy), int(r * 0.7), 255, -1)
            if cv2.mean(gray, mask=mask)[0] < 105:   # 表盘面应为亮色
                continue
            if best is None or r > best[2]:
                best = (cx, cy, r)
        if best is not None:
            dial = best
        if dial is None:
            circles = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT, dp=1.1, minDist=80,
                                       param1=110, param2=22, minRadius=26, maxRadius=90)
            if circles is not None:
                for c in np.round(circles[0, :]).astype(int):
                    cx, cy, r = int(c[0]), int(c[1]), int(c[2])
                    if cx - r < 0 or cy - r < 0 or cx + r >= w or cy + r >= h:
                        continue
                    mask = np.zeros_like(gray)
                    cv2.circle(mask, (cx, cy), int(r * 0.85), 255, -1)
                    if cv2.mean(gray, mask=mask)[0] > 105:
                        dial = (cx, cy, r)
                        break
        annotated = bgr.copy()
        if dial is None:
            return ({"item_name": spec.get("item_name", "指针表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "未检测到表盘",
                     "confidence": 0.0}, annotated)

        cx, cy, r = dial
        # 用表盘中心的深色轮毂（hub）精修圆心：Hough 圆心几像素的偏差会通过
        # “红色像素质心方向”放大成几度~十几度的角度误差。
        yy_d, xx_d = np.nonzero(gray < 80)
        dd_h = np.hypot(xx_d - cx, yy_d - cy)
        sel_h = dd_h < r * 0.30
        if int(sel_h.sum()) >= 15:
            cx = int(round(float(xx_d[sel_h].mean())))
            cy = int(round(float(yy_d[sel_h].mean())))
        roi = bgr[max(0, cy - r):cy + r, max(0, cx - r):cx + r]
        b = roi[:, :, 0].astype(np.int16)
        g = roi[:, :, 1].astype(np.int16)
        rr = roi[:, :, 2].astype(np.int16)
        red = (rr > 130) & (rr - g > 55) & (rr - b > 55)
        ys, xs = np.nonzero(red)
        if len(xs) < 25:
            return ({"item_name": spec.get("item_name", "指针表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "未检测到指针",
                     "confidence": 0.0}, annotated)
        ox, oy = max(0, cx - r), max(0, cy - r)
        dx = xs.astype(np.float32) + ox - cx
        dy = ys.astype(np.float32) + oy - cy
        dist = np.sqrt(dx * dx + dy * dy)
        # 只取 0.15r~0.62r 的红色像素：表盘末端 0.68r 以外还有两条红色“超限刻度”，
        # 若一并参与计算，在斜视角/指针较短时会与指针竞争主峰导致读数跳到满量程附近。
        sel = (dist > r * 0.15) & (dist < r * 0.62)
        dx, dy, dist = dx[sel], dy[sel], dist[sel]
        if len(dx) < 15:
            return ({"item_name": spec.get("item_name", "指针表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "指针像素不足",
                     "confidence": 0.0}, annotated)
        # 指针方向：按角度直方图取主峰（表盘末端还有一段红色“超限刻度”，
        # 直接对所有红像素求加权平均会被它拉偏），再在主峰邻域内做加权平均。
        ang = np.degrees(np.arctan2(-dy, dx))            # 图像坐标系角度，y 向上
        bins = np.arange(-180.0, 181.0, 5.0)
        hist, edges = np.histogram(ang, bins=bins, weights=dist)
        # 环形平滑（首尾相接）
        hs = np.convolve(np.concatenate([hist[-2:], hist, hist[:2]]), np.ones(3) / 3.0, mode="same")[2:-2]
        peak = 0.5 * (edges[int(np.argmax(hs))] + edges[int(np.argmax(hs)) + 1])
        d_ang = (ang - peak + 180.0) % 360.0 - 180.0
        sel2 = np.abs(d_ang) <= 30.0
        if sel2.sum() < 10:
            sel2 = np.ones_like(d_ang, dtype=bool)
        w2 = dist[sel2]
        ux = np.sum(dx[sel2] * w2) / np.sum(w2)
        uy = np.sum(dy[sel2] * w2) / np.sum(w2)
        phi_img = math.degrees(math.atan2(-uy, ux))      # screen angle, CCW from +x, y up
        phi_img += float(cfg.get("angle_offset_deg", 0.0))
        phi_img = (phi_img + 180.0) % 360.0 - 180.0
        zero = float(cfg.get("zero_angle_deg", 225.0))
        sweep = float(cfg.get("sweep_deg", -270.0))       # negative = clockwise
        # 角度展开：将测量角映射到 [zero, zero+sweep] 区间
        if sweep < 0:
            diff = (zero - phi_img) % 360.0
            span = -sweep
        else:
            diff = (phi_img - zero) % 360.0
            span = sweep
        frac = max(0.0, min(1.0, diff / span))
        vmin, vmax = float(spec.get("v_min", 0.0)), float(spec.get("v_max", 1.0))
        value = vmin + frac * (vmax - vmin)
        precision = int(spec.get("precision", 2))
        value_text = f"{value:.{precision}f}"

        low, high = float(spec.get("low_limit", vmin)), float(spec.get("high_limit", vmax))
        status = "normal"
        detail = f"在正常范围 {low}~{high} {spec.get('unit','')} 内"
        if value > high:
            status = "alarm"
            detail = f"读数超过上限 {high} {spec.get('unit','')}"
        elif value < low:
            status = "alarm"
            detail = f"读数低于下限 {low} {spec.get('unit','')}"

        conf = min(0.99, 0.6 + len(dx) / 900.0)
        # annotate
        cv2.circle(annotated, (cx, cy), r, (0, 220, 255), 2)
        ang = math.radians(phi_img - float(cfg.get("angle_offset_deg", 0.0)))
        p1 = (int(cx + r * 0.15 * math.cos(ang)), int(cy - r * 0.15 * math.sin(ang)))
        p2 = (int(cx + r * 0.85 * math.cos(ang)), int(cy - r * 0.85 * math.sin(ang)))
        cv2.arrowedLine(annotated, p1, p2, (0, 255, 0), 2, tipLength=0.25)
        color = (0, 0, 255) if status != "normal" else (0, 220, 0)
        draw_label(annotated, f"{spec.get('item_name','')} {value_text} {spec.get('unit','')}",
                   (max(5, cx - r - 20), max(25, cy - r - 12)), color)
        return ({"item_name": spec.get("item_name", "指针表"), "value": round(value, precision + 1),
                 "value_text": value_text, "unit": spec.get("unit", ""), "status": status,
                 "detail": detail, "confidence": round(conf, 2),
                 "extra": {"needle_angle_deg": round(phi_img, 1), "dial": [int(cx), int(cy), int(r)]}}, annotated)

    # ------------------------------------------------------------------ digital meter (7-seg OCR)
    def inspect_digital(self, bgr, spec):
        bgr = normalize_baseline(bgr)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        v = hsv[:, :, 2]
        dark = (v < 60).astype(np.uint8) * 255
        dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        disp = None
        best_key = (-1, 0)
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            area = w * h
            aspect = w / max(1.0, h)
            if not (4000 < area < 60000 and 1.2 < aspect < 3.2):
                continue
            roi = bgr[y:y + h, x:x + w]
            b = roi[:, :, 0].astype(np.int16)
            g = roi[:, :, 1].astype(np.int16)
            r = roi[:, :, 2].astype(np.int16)
            green_n = int(((g > 110) & (g - r > 40) & (g - b > 40)).sum())
            key = (green_n, area)
            if key > best_key:
                best_key = key
                disp = (x, y, w, h)
        annotated = bgr.copy()
        if disp is None:
            return ({"item_name": spec.get("item_name", "数字表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "未检测到数码显示屏",
                     "confidence": 0.0}, annotated)
        x0, y0, dw, dh = disp
        roi = bgr[y0:y0 + dh, x0:x0 + dw]
        b = roi[:, :, 0].astype(np.int16)
        g = roi[:, :, 1].astype(np.int16)
        r = roi[:, :, 2].astype(np.int16)
        green = ((g > 110) & (g - r > 40) & (g - b > 40)).astype(np.uint8)
        if int(green.sum()) < 60:
            return ({"item_name": spec.get("item_name", "数字表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "未检测到数码管字符",
                     "confidence": 0.0}, annotated)
        # 连通域分割：每个笔画段（a~g）和小数点都是独立连通域。
        # 小数点在像素上“又小又方”，据此与笔画段区分；剩余笔画段按 x 区间重叠
        # 聚合成数字（同一数字至少有一条横段 a/d/g 跨越整个字宽，或如“1”的两竖段
        # 相互重叠，因此按 x 重叠做并查集即可稳定分组）。
        num, _labels, stats, _ = cv2.connectedComponentsWithStats(green, connectivity=8)
        comps = []
        for i in range(1, num):
            cx, cy, cw, ch, area = [int(v) for v in stats[i]]
            if area < 6:
                continue
            comps.append({"x0": cx, "x1": cx + cw - 1, "y0": cy, "y1": cy + ch - 1,
                          "w": cw, "h": ch, "area": area})
        if not comps:
            return ({"item_name": spec.get("item_name", "数字表"), "value": None, "value_text": "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": "未检测到数码管字符",
                     "confidence": 0.0}, annotated)
        max_ch = max(c["h"] for c in comps)
        dots = []
        segs = []
        for c in comps:
            # 小数点：宽高都远小于数字高度（约 0.1~0.25 倍），且近似方形
            if c["h"] <= 0.35 * max_ch and c["w"] <= 0.35 * max_ch and c["h"] >= 3 and c["w"] >= 3 \
                    and 0.5 <= c["w"] / float(c["h"]) <= 2.0:
                dots.append(c)
            else:
                segs.append(c)
        # 并查集按 x 重叠聚合笔画段
        parent = list(range(len(segs)))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                if segs[i]["x0"] <= segs[j]["x1"] and segs[j]["x0"] <= segs[i]["x1"]:
                    ra, rb = find(i), find(j)
                    if ra != rb:
                        parent[rb] = ra
        groups = {}
        for i, c in enumerate(segs):
            groups.setdefault(find(i), []).append(c)
        info = []
        for g in groups.values():
            x0g = min(c["x0"] for c in g)
            x1g = max(c["x1"] for c in g)
            y0g = min(c["y0"] for c in g)
            y1g = max(c["y1"] for c in g)
            info.append({"x0": x0g, "x1": x1g, "y0": y0g, "y1": y1g,
                         "w": x1g - x0g + 1, "h": y1g - y0g + 1})
        max_h = max(i["h"] for i in info) if info else 1
        digits = [i for i in info if i["h"] > 0.55 * max_h]
        if dots and digits:
            dg_bottom = max(i["y1"] for i in digits)
            dg_h = max(i["h"] for i in digits)
            dots = [d for d in dots if abs(d["y1"] - dg_bottom) <= 0.35 * dg_h]
        digits.sort(key=lambda d: d["x0"])
        chars = []
        confs = []
        for d in digits:
            lit = ""
            for seg, (u, v) in SEG_SAMPLES.items():
                px = int(d["x0"] + u * (d["w"] - 1))
                py = int(d["y0"] + v * (d["h"] - 1))
                win = green[max(0, py - 2):py + 3, max(0, px - 2):px + 3]
                if win.sum() >= 2:
                    lit += seg
            lit_set = set(lit)
            ch = "?"
            for digit, seg_set in SEG_MAP.items():
                if set(seg_set) == lit_set:
                    ch = str(digit)
                    break
            chars.append((ch, d))
            confs.append(1.0 if ch != "?" else 0.0)
        # decimal point: small cluster located after a digit
        dp_after = None
        if dots and len(chars) >= 2:
            dot = max(dots, key=lambda i: i["w"] * i["h"])
            dcenter = (dot["x0"] + dot["x1"]) / 2.0
            for idx in range(len(chars) - 1):
                if chars[idx][1]["x1"] - 2 <= dcenter <= chars[idx + 1][1]["x0"] + 2:
                    dp_after = idx + 1
                    break
        text = ""
        for idx, (ch, d) in enumerate(chars):
            text += ch
            if dp_after is not None and idx + 1 == dp_after:
                text += "."
        annotated = bgr.copy()
        cv2.rectangle(annotated, (x0, y0), (x0 + dw, y0 + dh), (0, 220, 255), 2)
        for ch, d in chars:
            cv2.rectangle(annotated, (x0 + d["x0"], y0 + d["y0"]), (x0 + d["x1"], y0 + d["y1"]), (0, 255, 0), 1)

        ok = all(c != "?" for c, _ in chars) and len(chars) > 0
        if not ok:
            return ({"item_name": spec.get("item_name", "数字表"), "value": None, "value_text": text or "--",
                     "unit": spec.get("unit", ""), "status": "alarm", "detail": f"字符识别不完整: {text}",
                     "confidence": round(float(np.mean(confs)) if confs else 0.0, 2)}, annotated)
        value = float(text)
        low, high = float(spec.get("low_limit", 0.0)), float(spec.get("high_limit", 1e9))
        status = "normal"
        detail = f"在正常范围 {low}~{high} {spec.get('unit','')} 内"
        if value > high:
            status = "alarm"
            detail = f"读数超过上限 {high} {spec.get('unit','')}"
        elif value < low:
            status = "alarm"
            detail = f"读数低于下限 {low} {spec.get('unit','')}"
        color = (0, 0, 255) if status != "normal" else (0, 220, 0)
        draw_label(annotated, f"{spec.get('item_name','')} {text} {spec.get('unit','')}",
                   (max(5, x0 - 10), max(25, y0 - 12)), color)
        return ({"item_name": spec.get("item_name", "数字表"), "value": value, "value_text": text,
                 "unit": spec.get("unit", ""), "status": status, "detail": detail,
                 "confidence": round(float(np.mean(confs)), 2), "extra": {"display_box": [int(x0), int(y0), int(dw), int(dh)]}},
                annotated)

    # ------------------------------------------------------------------ indicator lights
    def inspect_lights(self, bgr, spec):
        bgr = normalize_baseline(bgr)
        cfg = self.vcfg["indicator_lights"]
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        masks = {
            "red": (((H <= 8) | (H >= 172)) & (S > 120) & (V > 130)),
            "green": ((H >= 45) & (H <= 85) & (S > 100) & (V > 110)),
            "yellow": ((H > 15) & (H < 38) & (S > 120) & (V > 130)),
        }
        detections = []
        for cname, mask in masks.items():
            m = (mask.astype(np.uint8)) * 255
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in cnts:
                area = cv2.contourArea(cnt)
                if area < float(cfg.get("min_area", 260)) or area > float(cfg.get("max_area", 4000)):
                    continue
                perim = cv2.arcLength(cnt, True)
                if perim <= 0:
                    continue
                circ = 4 * math.pi * area / (perim * perim)
                if circ < float(cfg.get("min_circularity", 0.55)):
                    continue
                (cx, cy), rad = cv2.minEnclosingCircle(cnt)
                # 实心圆灯珠的填充率接近 1；数码管等由多段拼成的绿色色块填充率明显偏低
                fill = area / max(1e-6, math.pi * rad * rad)
                if fill < float(cfg.get("min_fill", 0.75)):
                    continue
                detections.append({"color": cname, "cx": float(cx), "cy": float(cy), "r": float(rad),
                                   "area": float(area), "circ": float(circ)})
        detections.sort(key=lambda d: d["cx"])
        labels = spec.get("labels", [])
        expected = spec.get("expected", [])
        annotated = bgr.copy()
        lamps = []
        alarms = []
        for i, det in enumerate(detections):
            label = labels[i] if i < len(labels) else f"L{i + 1}"
            exp = expected[i] if i < len(expected) else "green"
            ok = det["color"] == exp
            if not ok:
                alarms.append(f"{label}指示灯异常(实际{COLOR_NAMES.get(det['color'], det['color'])}/期望{COLOR_NAMES.get(exp, exp)})")
            lamps.append({"label": label, "color": det["color"], "expected": exp, "ok": ok})
            col = (0, 0, 255) if not ok else (0, 220, 0)
            cv2.circle(annotated, (int(det["cx"]), int(det["cy"])), int(det["r"] + 4), col, 2)
            draw_label(annotated, f"{label}:{COLOR_NAMES.get(det['color'], det['color'])}",
                       (int(det["cx"] - det["r"] - 10), int(det["cy"] + det["r"] + 18)), col, size=16)
        if len(detections) < len(expected):
            status = "alarm"
            detail = f"检测到 {len(detections)} 个指示灯，少于期望的 {len(expected)} 个"
            conf = 0.5
        elif alarms:
            status = "alarm"
            detail = "；".join(alarms)
            conf = 0.95
        else:
            status = "normal"
            detail = "全部指示灯状态正常(" + "/".join(COLOR_NAMES.get(c, c) for c in expected) + ")"
            conf = 0.96
        summary = "/".join(COLOR_NAMES.get(l["color"], l["color"]) for l in lamps) if lamps else "--"
        return ({"item_name": spec.get("item_name", "指示灯状态"), "value": len(lamps), "value_text": summary,
                 "unit": "", "status": status, "detail": detail, "confidence": conf,
                 "extra": {"lamps": lamps}}, annotated)

    # ------------------------------------------------------------------ thermal
    def inspect_thermal(self, bgr, spec):
        bgr = normalize_baseline(bgr)
        cfg = self.vcfg["thermal"]
        # 目标存在性校验：画面过于均匀（如正对近墙）或看不到泵组蓝色机身时，
        # 说明停位异常/未对准设备，返回 error 由任务编排重新对位复核，
        # 避免把环境温度当作设备温度上报（漏检）。
        if float(bgr.std()) < 8.0:
            return ({"item_name": spec.get("item_name", "红外测温"), "value": None, "value_text": "--",
                     "unit": "℃", "status": "error", "detail": "画面异常（未获取到有效场景）",
                     "confidence": 0.0}, bgr.copy())
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        blue = ((hsv[:, :, 0] >= 95) & (hsv[:, :, 0] <= 125) & (hsv[:, :, 1] > 80) & (hsv[:, :, 2] > 60))
        if float(blue.mean()) < 0.004:
            return ({"item_name": spec.get("item_name", "红外测温"), "value": None, "value_text": "--",
                     "unit": "℃", "status": "error", "detail": "未检测到泵组目标（未对准设备）",
                     "confidence": 0.0}, bgr.copy())
        temp = self.temp_map(bgr)
        base = float(cfg["base_temp"])
        t_max_raw = float(temp.max())
        thr = base + 0.55 * (t_max_raw - base)
        mask = temp >= thr
        if mask.sum() < 20:
            mask = temp >= (t_max_raw - 1.0)
        ys, xs = np.nonzero(mask)
        t_hot = float(np.percentile(temp[mask], 95))
        cx, cy = float(xs.mean()), float(ys.mean())
        color = self.temp_to_color(temp)
        annotated = color.copy()
        r = int(max(10, math.sqrt(mask.sum() / math.pi) * 1.4))
        cv2.circle(annotated, (int(cx), int(cy)), r, (255, 255, 255), 2)
        cv2.circle(annotated, (int(cx), int(cy)), 3, (255, 255, 255), -1)
        low, high = float(spec.get("low_limit", 0.0)), float(spec.get("high_limit", 75.0))
        status = "normal"
        detail = f"最高温度 {t_hot:.1f} ℃，在正常范围 {low:.0f}~{high:.0f} ℃ 内"
        if t_hot > high:
            status = "alarm"
            detail = f"最高温度 {t_hot:.1f} ℃，超过上限 {high:.0f} ℃"
        elif t_hot < low:
            status = "alarm"
            detail = f"温度 {t_hot:.1f} ℃ 低于下限 {low:.0f} ℃"
        tcol = (0, 0, 255) if status != "normal" else (0, 255, 0)
        draw_label(annotated, f"{spec.get('item_name','')} {t_hot:.1f} C", (10, 26), tcol)
        conf = 0.95 if mask.sum() >= 20 else 0.6
        return ({"item_name": spec.get("item_name", "红外测温"), "value": round(t_hot, 1),
                 "value_text": f"{t_hot:.1f}", "unit": "℃", "status": status, "detail": detail,
                 "confidence": conf, "extra": {"hot_center": [round(cx, 1), round(cy, 1)], "hot_area": int(mask.sum())}},
                annotated)


def main(args=None):
    rclpy.init(args=args)
    node = VisionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
from sensor_msgs.msg import CompressedImage, Image
