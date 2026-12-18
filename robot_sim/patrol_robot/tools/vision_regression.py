#!/usr/bin/env python3
"""巡检机器人 视觉识别回归测试（边界样本集）。

样本来源：
  A. 5 个巡检点标准停位点的渲染帧
  B. 停位点扰动：位置偏移 ±0.12 m / 偏航偏移 ±0.15~0.20 rad（模拟导航到点误差）
  C. 图像退化：亮度变化、高斯模糊、JPEG 压缩、旋转 ±2.5°、高斯噪声

输出：docs/vision_regression.md（汇总 + 失败明细），并在终端打印摘要。
运行：source /opt/ros/jazzy/setup.bash && source ~/patrol_robot/install/setup.bash && python3 tools/vision_regression.py
"""
import math
import os
import sys

import cv2
import numpy as np
import rclpy

from patrol_sim.virtual_camera_node import VirtualCamera
from patrol_sim.vision_node import VisionNode

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_MD = os.path.join(os.path.dirname(HERE), "docs", "vision_regression.md")

# 真值（与 gen_world.py 场景一致）
TRUTH = {
    "P1": {"pointer_meter": {"value": 11.3, "tol": 0.45, "status": "alarm"},
           "indicator_lights": {"text": "绿/绿/绿", "status": "normal"}},
    "P2": {"digital_meter": {"text": "245.6", "status": "normal"},
           "indicator_lights": {"text": "绿/绿/绿", "status": "normal"}},
    "P3": {"thermal": {"value": 84.0, "tol": 6.0, "status": "alarm"}},
    "P4": {"pointer_meter": {"value": 0.42, "tol": 0.06, "status": "normal"}},
    "P5": {"digital_meter": {"text": "398.2", "status": "normal"},
           "indicator_lights": {"text": "绿/红/绿", "status": "alarm"}},
}
TASK_FN = {"pointer_meter": "inspect_pointer", "digital_meter": "inspect_digital",
           "indicator_lights": "inspect_lights", "thermal": "inspect_thermal"}
POSE = {  # odom 系停位点 (x, y, yaw)
    "P1": (2.62, 5.45, 0.0), "P2": (6.40, 1.37, 1.5708), "P3": (9.40, 1.37, 1.5708),
    "P4": (12.98, 5.05, 3.1416), "P5": (8.40, 7.73, -1.5708),
}
POSE_PERT = [(0.12, 0.0, 0.0), (-0.12, 0.0, 0.0), (0.0, 0.12, 0.15), (0.0, -0.12, -0.15), (0.10, 0.10, 0.20)]


def degrade(img, kind):
    if kind == "bright_down":
        return np.clip(img.astype(np.float32) * 0.85, 0, 255).astype(np.uint8)
    if kind == "bright_up":
        return np.clip(img.astype(np.float32) * 1.12, 0, 255).astype(np.uint8)
    if kind == "blur":
        return cv2.GaussianBlur(img, (3, 3), 0.8)
    if kind == "jpeg55":
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 55])
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if kind == "rot_pos":
        return rotate(img, 2.5)
    if kind == "rot_neg":
        return rotate(img, -2.5)
    if kind == "noise":
        rng = np.random.default_rng(7)
        n = rng.normal(0, 6.0, img.shape).astype(np.float32)
        return np.clip(img.astype(np.float32) + n, 0, 255).astype(np.uint8)
    raise ValueError(kind)


def rotate(img, deg):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), deg, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)


def check(pid, task, item):
    t = TRUTH[pid][task]
    if item.get("status") != t["status"]:
        return False, f"status={item.get('status')} 期望 {t['status']}"
    if task == "pointer_meter":
        v = item.get("value")
        if v is None or abs(float(v) - t["value"]) > t["tol"]:
            return False, f"value={v} 期望 {t['value']}±{t['tol']}"
        return True, ""
    if task == "thermal":
        v = item.get("value")
        if v is None or abs(float(v) - t["value"]) > t["tol"]:
            return False, f"value={v} 期望 {t['value']}±{t['tol']}"
        return True, ""
    if task in ("digital_meter", "indicator_lights"):
        if item.get("value_text") != t["text"]:
            return False, f"text={item.get('value_text')} 期望 {t['text']}"
        return True, ""
    return False, "unknown task"


def evaluate(vis, pid, img, label, group, rows):
    ok_all = True
    detail = []
    for task in vis.points[pid].get("tasks", []):
        spec = vis.points[pid].get(task, {})
        try:
            item, _ = getattr(vis, TASK_FN[task])(img, spec)
        except Exception as exc:  # noqa: BLE001
            item = {"status": "error", "value_text": "--", "value": None, "detail": str(exc)}
        ok, msg = check(pid, task, item)
        ok_all = ok_all and ok
        val = item.get("value_text", "--")
        detail.append(f"{task}={val}{'✓' if ok else '✗(' + msg + ')'}")
    rows.append({"group": group, "label": label, "pid": pid, "ok": ok_all, "detail": "; ".join(detail)})
    return ok_all


def main():
    rclpy.init()
    cam = VirtualCamera()
    vis = VisionNode()
    rows = []
    cache = {}

    # A. 标准停位点
    for pid, (x, y, yaw) in POSE.items():
        cam.pose = (x, y, yaw)
        img = cam.render()
        cache[pid] = img
        evaluate(vis, pid, img, f"{pid} 标准停位", "A-标准停位", rows)

    # B. 位姿扰动
    for pid, (x, y, yaw) in POSE.items():
        for k, (dx, dy, dyaw) in enumerate(POSE_PERT):
            cam.pose = (x + dx, y + dy, yaw + dyaw)
            img = cam.render()
            evaluate(vis, pid, img, f"{pid} 扰动#{k + 1} (dx={dx:+.2f},dy={dy:+.2f},dyaw={dyaw:+.2f})", "B-位姿扰动", rows)

    # C. 图像退化
    kinds = ["bright_down", "bright_up", "blur", "jpeg55", "rot_pos", "rot_neg", "noise"]
    for pid, img0 in cache.items():
        for kind in kinds:
            evaluate(vis, pid, degrade(img0, kind), f"{pid} 退化[{kind}]", "C-图像退化", rows)

    total = len(rows)
    passed = sum(1 for r in rows if r["ok"])
    groups = {}
    for r in rows:
        g = groups.setdefault(r["group"], [0, 0])
        g[0] += 1
        g[1] += 1 if r["ok"] else 0

    lines = ["# 视觉识别回归测试报告", "",
             f"- 生成时间：{__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 样本总数：{total}，通过：{passed}，通过率：{passed / total * 100:.1f}%", "",
             "## 分组汇总", "", "| 分组 | 样本数 | 通过 | 通过率 |", "|---|---|---|---|"]
    for g, (n, p) in groups.items():
        lines.append(f"| {g} | {n} | {p} | {p / n * 100:.1f}% |")
    fails = [r for r in rows if not r["ok"]]
    lines += ["", "## 失败明细", ""]
    if not fails:
        lines.append("无失败样本。")
    else:
        lines += ["| 分组 | 样本 | 点位 | 详情 |", "|---|---|---|---|"]
        for r in fails:
            lines.append(f"| {r['group']} | {r['label']} | {r['pid']} | {r['detail']} |")
    lines += ["", "## 全量样本明细", "", "| 分组 | 样本 | 点位 | 结果 | 识别输出 |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['group']} | {r['label']} | {r['pid']} | {'通过' if r['ok'] else '失败'} | {r['detail']} |")
    os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(f"TOTAL {total} PASS {passed} ({passed / total * 100:.1f}%)")
    for g, (n, p) in groups.items():
        print(f"  {g}: {p}/{n}")
    for r in fails[:25]:
        print(f"  FAIL [{r['group']}] {r['label']}: {r['detail']}")
    print("report:", OUT_MD)
    vis.destroy_node()
    cam.destroy_node()
    rclpy.shutdown()
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
