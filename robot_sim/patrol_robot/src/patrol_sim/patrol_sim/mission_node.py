#!/usr/bin/env python3
"""巡检机器人 巡检任务编排节点。

职责：
  * 接收 /mission/command (JSON: {"cmd": "start"|"stop"})，按 mission.yaml 顺序调度巡检点
  * 通过 Nav2 NavigateToPose 自主导航到每个巡检点
  * 到点停稳后向 vision_node 发起识别请求，汇总巡检记录并上报平台 (console REST API)
  * 电量管理：模拟耗电，低于阈值自动返回充电桩充电，充至恢复阈值后回到断点继续巡检
  * 2 Hz 发布 /mission/status 供监控大屏展示
"""
import json
import math
import os
import time
import urllib.request
from datetime import datetime

import rclpy
import yaml
from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from std_msgs.msg import String


def yaw_to_quat(yaw):
    return math.sin(yaw / 2.0), math.cos(yaw / 2.0)


class MissionNode(Node):
    def __init__(self):
        super().__init__("mission_node")
        pkg = get_package_share_directory("patrol_sim")
        self.declare_parameter("mission_file", os.path.join(pkg, "config", "mission.yaml"))
        self.declare_parameter("console_url", "http://127.0.0.1:8080")
        self.declare_parameter("autostart", False)

        with open(self.get_parameter("mission_file").value, "r", encoding="utf-8") as fh:
            self.cfg = yaml.safe_load(fh)["mission"]
        self.points = self.cfg["points"]
        self.dock = self.cfg["dock"]
        self.bat_cfg = self.cfg["battery"]
        self.console_url = self.get_parameter("console_url").value.rstrip("/")

        # state
        self.state = "IDLE"
        self.mode = "idle"
        self.mission_id = None
        self.index = 0
        self.resume_index = None
        self.goal_type = None
        self.goal_handle = None
        self._ignore_goal = None
        self._goal_pending = False
        self._goal_sent_at = 0.0
        self.cancelling = False
        self.retries = 0
        self.battery = float(self.bat_cfg["initial"])
        self.charging = False
        self.stats = {"normal": 0, "alarm": 0, "done": 0}
        self.alerts = 0
        self.points_status = {}
        self.event = "系统就绪，等待任务指令"
        self.distance_remaining = None
        self.inspect_req_id = None
        self.inspect_point = None
        self.inspect_t0 = 0.0
        self.settle_ticks = 0
        self.pending_point = None
        self.inspect_retries = 0
        self.last_record = None
        self.last_tick_sim = None
        self.last_odom = None
        self.last_odom_yaw = 0.0

        self.nav_client = ActionClient(self, NavigateToPose, "navigate_to_pose")
        self.create_subscription(Odometry, "/odom", self.odom_cb, 20)
        self.create_subscription(String, "/mission/command", self.command_cb, 10)
        self.create_subscription(String, "/patrol/inspect_result", self.inspect_result_cb, 10)
        self.req_pub = self.create_publisher(String, "/patrol/inspect_request", 10)
        self.status_pub = self.create_publisher(String, "/mission/status", 10)
        self.create_timer(0.1, self.tick)
        self.create_timer(0.5, self.publish_status)
        self.get_logger().info("mission_node started, points=%d" % len(self.points))
        self._autostart_done = False
        if self.get_parameter("autostart").value:
            self.create_timer(2.0, self._autostart_once)

    # ------------------------------------------------------------- callbacks
    def _autostart_once(self):
        if self._autostart_done:
            return
        self._autostart_done = True
        if self.state == "IDLE":
            self.start_mission()

    def odom_cb(self, msg: Odometry):
        p = msg.pose.pose.position
        q = msg.pose.pose.orientation
        self.last_odom = (p.x, p.y)
        self.last_odom_yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))

    def command_cb(self, msg: String):
        try:
            cmd = json.loads(msg.data).get("cmd", "")
        except Exception:
            cmd = msg.data.strip()
        self.get_logger().info(f"command: {cmd}")
        if cmd == "start":
            self.start_mission()
        elif cmd == "stop":
            self.stop_mission()

    # ------------------------------------------------------------- http helpers
    def post_json(self, path, payload):
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(self.console_url + path, data=data,
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                resp.read()
            return True
        except Exception as exc:
            self.get_logger().warn(f"POST {path} failed: {exc}")
            return False

    def post_event(self, text):
        """上报运行事件到平台（写入 events 表，供大屏事件时间线展示）。"""
        self.post_json("/api/event", {"mission_id": self.mission_id or "", "event": text})

    # ------------------------------------------------------------- mission control
    def start_mission(self):
        if self.state not in ("IDLE", "COMPLETED"):
            self.get_logger().warn(f"cannot start in state {self.state}")
            return
        self.mission_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.index = 0
        self.resume_index = None
        self.retries = 0
        self.cancelling = False
        self.battery = float(self.bat_cfg["initial"])
        self.charging = False
        self.stats = {"normal": 0, "alarm": 0, "done": 0}
        self.alerts = 0
        self.points_status = {}
        self.last_record = None
        self.mode = "patrolling"
        self.event = "开始自主巡检任务"
        # 注意：必须写 start_record（入库），不能写 /api/mission/start（那个接口会回发 start 命令造成回环）
        self.post_json("/api/mission/start_record", {
            "mission_id": self.mission_id, "robot": self.cfg.get("robot_name", "巡检机器人-01"),
            "total_points": len(self.points),
            "points": [{"id": p["id"], "name": p["name"]} for p in self.points],
        })
        self.get_logger().info(f"mission {self.mission_id} started")
        self.go_to_point(0)

    def stop_mission(self):
        if self.state == "IDLE":
            return
        self.cancelling = True
        if self.goal_handle is not None:
            self.goal_handle.cancel_goal_async()
        self.goal_handle = None
        self.charging = False
        self.state = "IDLE"
        self.mode = "idle"
        self.event = "任务已被手动停止"
        if self.mission_id:
            self.post_json("/api/mission/end", {"mission_id": self.mission_id, "status": "stopped",
                                                "stats": self.stats, "alerts": self.alerts})
        self.mission_id = None

    # ------------------------------------------------------------- navigation
    def send_goal(self, x, y, yaw, goal_type):
        self._goal_sent_at = time.time()
        if not self.nav_client.wait_for_server(timeout_sec=5.0):
            self.event = "等待导航服务就绪…"
            self._goal_pending = False
            self.get_logger().warn("navigate_to_pose action server not available, will retry")
            return False
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = "map"
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = float(x)
        goal.pose.pose.position.y = float(y)
        qz, qw = yaw_to_quat(float(yaw))
        goal.pose.pose.orientation.z = qz
        goal.pose.pose.orientation.w = qw
        self.goal_type = goal_type
        self.distance_remaining = None
        self._ignore_goal = None
        self._goal_pending = True
        fut = self.nav_client.send_goal_async(goal, feedback_callback=self.goal_feedback_cb)
        fut.add_done_callback(self.goal_response_cb)
        return True

    def goal_feedback_cb(self, feedback_msg):
        try:
            self.distance_remaining = float(feedback_msg.feedback.distance_remaining)
        except Exception:
            pass

    def goal_response_cb(self, future):
        self._goal_pending = False
        try:
            handle = future.result()
        except Exception as exc:
            self.get_logger().error(f"goal send failed: {exc}")
            handle = None
        if handle is None or not handle.accepted:
            self.get_logger().warn("goal rejected")
            self.on_goal_failed("目标被拒绝")
            return
        self.goal_handle = handle
        result_future = handle.get_result_async()
        result_future.add_done_callback(lambda f, h=handle: self.goal_result_cb(f, h))

    def goal_result_cb(self, future, handle=None):
        if handle is not None and handle is self._ignore_goal:
            return
        if handle is not None and self.goal_handle is not None and self.goal_handle is not handle:
            # 过期目标的回调（例如低电量取消后已发出新目标），忽略
            return
        try:
            result = future.result()
            status = result.status
        except Exception as exc:
            self.get_logger().error(f"goal result error: {exc}")
            status = GoalStatus.STATUS_ABORTED
        if handle is None or self.goal_handle is handle:
            self.goal_handle = None
        if self.cancelling:
            return
        if status == GoalStatus.STATUS_SUCCEEDED:
            self.on_goal_succeeded()
        elif status == GoalStatus.STATUS_CANCELED:
            pass
        else:
            self.on_goal_failed(f"导航失败(status={status})")

    def on_goal_failed(self, reason):
        # 到点失败但机器人已在点位附近（<0.5m）时，不再重试而是直接就位识别，
        # 避免控制器在终点附近原地微调反复 abort 导致跳过点位。
        if self.goal_type == "point" and self.index < len(self.points) and self.last_odom is not None:
            p = self.points[self.index]
            dist = math.hypot(self.last_odom[0] - float(p["x"]), self.last_odom[1] - float(p["y"]))
            if dist < 0.5:
                self.event = f"已到达 {p['name']} 附近（偏差 {dist:.2f} m），直接就位识别"
                self.get_logger().warn(self.event)
                self.retries = 0
                self.goal_handle = None
                self.state = "INSPECTING"
                self.pending_point = p
                self.settle_ticks = 15
                return
        self.retries += 1
        if self.retries <= 3:
            self.event = f"{reason}，第 {self.retries} 次重试"
            self.get_logger().warn(self.event)
            self._resend_current_goal()
        else:
            self.event = f"{reason}，重试失败，跳过"
            self.retries = 0
            if self.goal_type == "point":
                self.points_status[self.points[self.index]["id"]] = "error"
                self.index += 1
                self.after_point()
            else:
                self.state = "IDLE"
                self.mode = "idle"

    def _resend_current_goal(self):
        if self.goal_type == "point":
            p = self.points[self.index]
            self.send_goal(p["x"], p["y"], p["yaw"], "point")
        else:
            self.send_goal(self.dock["x"], self.dock["y"], self.dock["yaw"], self.goal_type)

    def on_goal_succeeded(self):
        self.retries = 0
        self.distance_remaining = 0.0
        if self.goal_type == "point":
            self.state = "INSPECTING"
            self.pending_point = self.points[self.index]
            self.settle_ticks = 15          # 1.5 s 停稳等待
            self.event = f"到达 {self.pending_point['name']}，准备采集识别"
            self.post_event(f"到达 {self.pending_point['id']} {self.pending_point['name']}，开始视觉识别")
        elif self.goal_type == "dock_charge":
            self.state = "CHARGING"
            self.charging = True
            self.mode = "charging"
            self.event = "已到达充电桩，开始自动充电"
        elif self.goal_type == "dock_return":
            self.state = "COMPLETED"
            self.charging = False
            self.mode = "idle"
            self.event = "巡检任务完成，机器人已返回充电桩"
            self.post_event("已返回充电桩，巡检任务完成")
            self.post_json("/api/mission/end", {"mission_id": self.mission_id, "status": "completed",
                                                "stats": self.stats, "alerts": self.alerts})
            self.mission_id = None

    def go_to_point(self, idx, retry=False):
        p = self.points[idx]
        self.state = "NAVIGATING"
        self.mode = "patrolling"
        self.goal_type = "point"
        if not retry:
            self.inspect_retries = 0
        self.event = f"前往 {p['name']}" if not retry else f"重新对位 {p['name']}（复核）"
        self.send_goal(p["x"], p["y"], p["yaw"], "point")

    def go_to_dock(self, goal_type, reason):
        self.state = "DOCKING"
        self.charging = False
        if goal_type == "dock_charge":
            self.post_event(f"{reason}（剩余电量 {self.battery:.0f}%）")
        if goal_type == "dock_charge":
            self.mode = "charging"
        self.event = reason
        self.send_goal(self.dock["x"], self.dock["y"], self.dock["yaw"], goal_type)

    # ------------------------------------------------------------- inspection
    def send_inspect_request(self):
        p = self.pending_point
        self.inspect_req_id = f"{self.mission_id}-{p['id']}-{int(time.time() * 1000) % 100000}"
        self.inspect_point = p
        self.inspect_t0 = time.time()
        msg = String()
        msg.data = json.dumps({"request_id": self.inspect_req_id, "point_id": p["id"]}, ensure_ascii=False)
        self.req_pub.publish(msg)
        self.event = f"正在识别 {p['name']} 巡检项"

    def inspect_result_cb(self, msg: String):
        if self.state != "INSPECTING" or self.inspect_req_id is None:
            return
        try:
            res = json.loads(msg.data)
        except Exception:
            return
        if res.get("request_id") != self.inspect_req_id:
            return
        p = self.inspect_point
        self.inspect_req_id = None
        self.process_inspection(p, res)

    def process_inspection(self, p, res):
        items = res.get("items", [])
        overall = res.get("overall", "normal")
        # 识别未通过（未检测到目标 / 字符不完整 / 指示灯数量不足）时，先重新对位复核，
        # 避免因停位偏转导致的“假告警”。真实越限告警（读数超限、灯色异常、温度超限）不触发复核。
        detect_fail = (not res.get("ok", False)) or any(
            it.get("status") == "error"
            or "未检测到" in (it.get("detail") or "")
            or "少于期望" in (it.get("detail") or "")
            or "字符识别不完整" in (it.get("detail") or "")
            for it in items)
        if detect_fail and self.inspect_retries < 2 and self.index < len(self.points):
            self.inspect_retries += 1
            self.event = f"{p['id']} {p['name']} 识别未通过，自动重新对位复核（第 {self.inspect_retries} 次）"
            self.get_logger().warn(self.event)
            self.post_event(self.event)
            self.inspect_req_id = None
            self.go_to_point(self.index, retry=True)
            return
        if not res.get("ok", False):
            overall = "error"
            items = [{"item": "system", "item_name": "识别", "status": "error",
                      "detail": res.get("error", "识别失败"), "value_text": "--", "confidence": 0.0}]
        self.stats["done"] += 1
        self.points_status[p["id"]] = overall
        if overall == "alarm":
            self.stats["alarm"] += 1
            self.alerts += sum(1 for it in items if it.get("status") == "alarm")
        else:
            self.stats["normal"] += 1
        self.last_record = {
            "point_id": p["id"], "point_name": p["name"], "overall": overall, "ts": res.get("ts", ""),
            "items": [{"item": it.get("item"), "item_name": it.get("item_name"),
                       "value_text": it.get("value_text"), "unit": it.get("unit", ""),
                       "status": it.get("status"), "detail": it.get("detail")} for it in items],
        }
        payload = {
            "mission_id": self.mission_id, "robot": self.cfg.get("robot_name", "巡检机器人-01"),
            "point_id": p["id"], "point_name": p["name"], "area": p.get("area", ""),
            "overall": overall, "ts": res.get("ts", ""), "items": items,
            "pose": {"x": p["x"], "y": p["y"], "yaw": p["yaw"]},
        }
        self.post_json("/api/inspection", payload)
        alarm_items = [it.get("item_name", "") for it in items if it.get("status") == "alarm"]
        if overall == "alarm":
            self.post_event(f"{p['id']} {p['name']} 识别完成：{', '.join(alarm_items)} 异常，已生成告警与工单")
        elif overall == "normal":
            self.post_event(f"{p['id']} {p['name']} 识别完成：全部巡检项正常")
        else:
            self.post_event(f"{p['id']} {p['name']} 识别异常：{items[0].get('detail', '') if items else ''}")
        self.get_logger().info(f"{p['id']} {p['name']} -> {overall}: " +
                               ", ".join(f"{it.get('item_name')}={it.get('value_text')}{it.get('unit','')}[{it.get('status')}]"
                                         for it in items))
        self.index += 1
        self.after_point()

    def after_point(self):
        if self.index >= len(self.points):
            self.resume_index = None
            self.go_to_dock("dock_return", "全部巡检点完成，返回充电桩")
            return
        if self.battery <= float(self.bat_cfg["low_threshold"]):
            self.resume_index = self.index
            self.go_to_dock("dock_charge", f"电量低于 {self.bat_cfg['low_threshold']:.0f}%，自动返回充电桩")
            return
        self.go_to_point(self.index)

    # ------------------------------------------------------------- main loop
    def tick(self):
        now = self.get_clock().now()
        sim_now = now.nanoseconds / 1e9
        dt = 0.0
        if self.last_tick_sim is not None:
            dt = max(0.0, min(1.0, sim_now - self.last_tick_sim))
        self.last_tick_sim = sim_now

        # battery model
        if self.state in ("NAVIGATING", "INSPECTING", "DOCKING"):
            dist = 0.0
            if self.last_odom is not None:
                if not hasattr(self, "_prev_odom"):
                    self._prev_odom = self.last_odom
                dist = math.hypot(self.last_odom[0] - self._prev_odom[0],
                                  self.last_odom[1] - self._prev_odom[1])
                self._prev_odom = self.last_odom
            self.battery = max(0.0, self.battery - float(self.bat_cfg["drain_per_sec"]) * dt
                               - float(self.bat_cfg["drain_per_meter"]) * dist)
            # 低电量自动回充（导航途中触发）
            if (self.state == "NAVIGATING" and self.goal_type == "point"
                    and self.battery <= float(self.bat_cfg["low_threshold"])):
                self.resume_index = self.index
                self.cancelling = True
                if self.goal_handle is not None:
                    self.goal_handle.cancel_goal_async()
                self.goal_handle = None
                self.cancelling = False
                self.go_to_dock("dock_charge", f"电量 {self.battery:.0f}% 低于阈值，自动返回充电桩")
        elif self.state == "CHARGING":
            self.battery = min(100.0, self.battery + float(self.bat_cfg["charge_rate_per_sec"]) * dt)
            if self.battery >= float(self.bat_cfg["resume_threshold"]):
                self.charging = False
                if self.resume_index is not None and self.resume_index < len(self.points):
                    idx = self.resume_index
                    self.resume_index = None
                    self.event = f"充电完成（电量 {self.battery:.0f}%），返回断点继续巡检"
                    self.post_event(f"充电完成（电量 {self.battery:.0f}%），从断点 {self.points[idx]['id']} {self.points[idx]['name']} 继续巡检")
                    self.go_to_point(idx)
                else:
                    self.resume_index = None
                    self.state = "COMPLETED"
                    self.mode = "idle"
                    self.event = "充电完成，任务结束"
                    self.post_json("/api/mission/end", {"mission_id": self.mission_id, "status": "completed",
                                                        "stats": self.stats, "alerts": self.alerts})
                    self.mission_id = None

        # 回桩到达判定（位置足够近即视为到桩；桩点只要求停靠，不要求精确朝向，
        # 避免 DWB 在桩点附近原地微调时反复触发 Failed to make progress）
        if self.state == "DOCKING" and self.goal_type in ("dock_charge", "dock_return") and self.last_odom is not None:
            ddx = self.last_odom[0] - float(self.dock["x"])
            ddy = self.last_odom[1] - float(self.dock["y"])
            if math.hypot(ddx, ddy) < 0.22:
                if self.goal_handle is not None:
                    self._ignore_goal = self.goal_handle
                    self.goal_handle.cancel_goal_async()
                    self.goal_handle = None
                self.distance_remaining = 0.0
                self.on_goal_succeeded()

        # 到点判定兜底：机器人在点位附近且朝向基本正确时直接进入识别，
        # 避免局部控制器在终点附近原地微调反复 abort 造成的长时间停留。
        if self.state == "NAVIGATING" and self.goal_type == "point" and self.index < len(self.points) \
                and self.last_odom is not None:
            p = self.points[self.index]
            d = math.hypot(self.last_odom[0] - float(p["x"]), self.last_odom[1] - float(p["y"]))
            dyaw = abs((self.last_odom_yaw - float(p["yaw"]) + math.pi) % (2 * math.pi) - math.pi)
            if d < 0.24 and dyaw < 0.25:
                if self.goal_handle is not None:
                    self._ignore_goal = self.goal_handle
                    self.goal_handle.cancel_goal_async()
                    self.goal_handle = None
                self.distance_remaining = 0.0
                self.on_goal_succeeded()

        # 导航目标发送失败/丢失时自动重试
        if (self.state in ("NAVIGATING", "DOCKING") and not self._goal_pending
                and self.goal_handle is None and self.goal_type
                and time.time() - self._goal_sent_at > 3.0):
            self._resend_current_goal()

        # inspection state machine
        if self.state == "INSPECTING":
            if self.inspect_req_id is None:
                if self.settle_ticks > 0:
                    self.settle_ticks -= 1
                else:
                    self.send_inspect_request()
            else:
                if time.time() - self.inspect_t0 > 22.0:
                    p = self.inspect_point
                    self.inspect_req_id = None
                    self.process_inspection(p, {"ok": False, "error": "识别超时"})

    # ------------------------------------------------------------- status
    def publish_status(self):
        p = None
        if self.state in ("NAVIGATING", "INSPECTING") and self.index < len(self.points):
            p = self.points[self.index]
        elif self.state == "DOCKING":
            p = self.dock
        status = {
            "ts": datetime.now().strftime("%H:%M:%S"),
            "mission_id": self.mission_id,
            "state": self.state,
            "mode": self.mode,
            "battery": round(self.battery, 1),
            "charging": self.charging,
            "index": self.index,
            "total": len(self.points),
            "current_point": {"id": p.get("id", "DOCK"), "name": p.get("name")} if p else None,
            "target": self.dock["name"] if self.goal_type in ("dock_charge", "dock_return") else (
                self.points[self.index]["name"] if self.index < len(self.points) else None),
            "goal_type": self.goal_type,
            "distance_remaining": round(self.distance_remaining, 2) if self.distance_remaining is not None else None,
            "stats": self.stats,
            "alerts": self.alerts,
            "points_status": self.points_status,
            "resume_index": self.resume_index,
            "event": self.event,
            "last_record": self.last_record,
        }
        out = String()
        out.data = json.dumps(status, ensure_ascii=False)
        self.status_pub.publish(out)


def main(args=None):
    rclpy.init(args=args)
    node = MissionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
