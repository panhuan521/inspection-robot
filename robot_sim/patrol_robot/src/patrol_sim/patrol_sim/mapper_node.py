#!/usr/bin/env python3
"""建图阶段自动巡航节点：沿厂区巡检环路低速行驶一周，供 slam_toolbox 建图，
完成后把 /map 话题上的栅格地图直接写成 nav2 格式（.pgm + .yaml）。

坐标均为 odom 坐标系（原点 = 充电桩，机器人初始位置）。
"""
import math
import os

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy

# odom frame waypoints (x, y) covering the whole patrol loop
WAYPOINTS = [
    (0.30, 2.25), (0.80, 3.95), (1.80, 5.45), (2.62, 5.45),
    (2.60, 3.55), (2.60, 1.37), (4.80, 1.30), (6.40, 1.37),
    (9.40, 1.37), (12.40, 1.30), (12.98, 2.55), (12.98, 5.05),
    (13.00, 7.15), (12.00, 7.80), (9.80, 7.80), (8.40, 7.73),
    (6.30, 7.80), (4.80, 7.80), (2.60, 7.65), (2.60, 5.45),
    (1.80, 5.45), (0.80, 3.95), (0.30, 2.25), (0.00, 0.00),
]


def yaw_from_quat(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


class MapperNode(Node):
    def __init__(self):
        super().__init__("mapper_node")
        self.declare_parameter("max_speed", 0.42)
        self.declare_parameter("wp_tolerance", 0.22)
        self.declare_parameter("save_name", "")
        self.max_speed = float(self.get_parameter("max_speed").value)
        self.tol = float(self.get_parameter("wp_tolerance").value)
        self.save_name = self.get_parameter("save_name").value

        self.pose = None
        self.idx = 0
        self.state = "DRIVING"
        self.timer_done = 0
        self.latest_map = None
        latched = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                             durability=DurabilityPolicy.TRANSIENT_LOCAL, history=HistoryPolicy.KEEP_LAST)
        self.create_subscription(Odometry, "/odom", self.odom_cb, 20)
        self.create_subscription(OccupancyGrid, "/map", self.map_cb, latched)
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_timer(0.05, self.control_loop)
        self.get_logger().info(f"mapper_node start, {len(WAYPOINTS)} waypoints")

    def map_cb(self, msg):
        self.latest_map = msg

    def odom_cb(self, msg):
        p = msg.pose.pose.position
        self.pose = (p.x, p.y, yaw_from_quat(msg.pose.pose.orientation))

    def control_loop(self):
        if self.state == "DRIVING":
            if self.pose is None:
                return
            x, y, yaw = self.pose
            tx, ty = WAYPOINTS[self.idx]
            dx, dy = tx - x, ty - y
            dist = math.hypot(dx, dy)
            if dist < self.tol:
                self.idx += 1
                self.get_logger().info(f"reached waypoint {self.idx}/{len(WAYPOINTS)} ({tx:.2f},{ty:.2f})")
                if self.idx >= len(WAYPOINTS):
                    self.stop_robot()
                    self.state = "SAVING"
                    self.timer_done = 0
                    self.get_logger().info("loop finished, waiting before saving map")
                return
            target_yaw = math.atan2(dy, dx)
            err = math.atan2(math.sin(target_yaw - yaw), math.cos(target_yaw - yaw))
            cmd = Twist()
            cmd.angular.z = max(-0.9, min(0.9, 1.6 * err))
            if abs(err) < 0.55:
                cmd.linear.x = self.max_speed * max(0.25, 1.0 - abs(err) / 0.55)
            else:
                cmd.linear.x = 0.0
            self.cmd_pub.publish(cmd)
        elif self.state == "SAVING":
            self.timer_done += 1
            if self.timer_done == 60:   # ~3 s after stop
                self.call_save()

    def stop_robot(self):
        self.cmd_pub.publish(Twist())

    def call_save(self):
        if not self.save_name:
            self.get_logger().warn("no save_name given, skip saving map")
            self.state = "FINISHED"
            return
        msg = self.latest_map
        if msg is None:
            self.get_logger().error("no /map message received, cannot save map")
            self.state = "FINISHED"
            return
        try:
            w, h = msg.info.width, msg.info.height
            res = msg.info.resolution
            data = np.array(msg.data, dtype=np.int16).reshape(h, w)
            # nav2 pgm: 占据(100)->0(黑), 空闲(0)->254(白), 未知(-1)->205(灰)
            img = np.full((h, w), 205, dtype=np.uint8)
            img[(data >= 0) & (data <= 25)] = 254
            img[data >= 65] = 0
            img = np.flipud(img)          # pgm 第 0 行对应世界 y 最大值
            # 四周补 12 格(0.6m)未知区域，避免外墙落在栅格边界被裁切
            pad = 12
            padded = np.full((h + 2 * pad, w + 2 * pad), 205, dtype=np.uint8)
            padded[pad:pad + h, pad:pad + w] = img
            img = padded
            w += 2 * pad
            h += 2 * pad
            out_dir = os.path.dirname(self.save_name)
            os.makedirs(out_dir, exist_ok=True)
            pgm_path = self.save_name + ".pgm"
            yaml_path = self.save_name + ".yaml"
            with open(pgm_path, "wb") as fh:
                fh.write(f"P5\n{w} {h}\n255\n".encode("ascii"))
                fh.write(img.tobytes())
            ox = float(msg.info.origin.position.x) - pad * res
            oy = float(msg.info.origin.position.y) - pad * res
            with open(yaml_path, "w", encoding="utf-8") as fh:
                fh.write(f"image: {os.path.basename(pgm_path)}\n")
                fh.write("mode: trinary\n")
                fh.write(f"resolution: {res:.4f}\n")
                fh.write(f"origin: [{ox:.4f}, {oy:.4f}, 0.0]\n")
                fh.write("negate: 0\n")
                fh.write("occupied_thresh: 0.65\n")
                fh.write("free_thresh: 0.25\n")
            self.get_logger().info(
                f"map saved: {pgm_path} ({w}x{h} @ {res} m/px, origin=({ox:.2f},{oy:.2f}))")
        except Exception as exc:  # noqa
            self.get_logger().error(f"save map failed: {exc}")
        self.state = "FINISHED"


def main(args=None):
    rclpy.init(args=args)
    node = MapperNode()
    try:
        while rclpy.ok() and node.state != "FINISHED":
            rclpy.spin_once(node, timeout_sec=0.1)
            if node.state == "SAVING_WAIT":
                if (node.get_clock().now() - node.save_t0).nanoseconds / 1e9 > 15.0:
                    node.get_logger().error("save_map timeout")
                    break
    except KeyboardInterrupt:
        pass
    finally:
        node.stop_robot()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
