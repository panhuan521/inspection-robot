#!/usr/bin/env python3
"""轻量级 2D 激光雷达仿真节点（CPU 射线投射）。

由于当前服务器为无 GPU 的虚拟机，Gazebo gpu_lidar 在软件渲染下无法稳定工作，
本节点根据厂区二维障碍几何（config/world_geometry.yaml）与机器人里程计位姿
进行精确的射线投射，发布标准 sensor_msgs/LaserScan，供 SLAM / Nav2 使用。
"""
import math

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import LaserScan


def yaw_from_quaternion(q):
    siny = 2.0 * (q.w * q.z + q.x * q.y)
    cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    return math.atan2(siny, cosy)


def ray_rect(ox, oy, dx, dy, rect, max_range):
    """Ray (origin, unit dir) vs axis-aligned rect (xmin,xmax,ymin,ymax). Return t or None."""
    xmin, xmax, ymin, ymax = rect
    tmin, tmax = 0.0, max_range
    if abs(dx) < 1e-9:
        if ox < xmin or ox > xmax:
            return None
    else:
        t1 = (xmin - ox) / dx
        t2 = (xmax - ox) / dx
        if t1 > t2:
            t1, t2 = t2, t1
        tmin = max(tmin, t1)
        tmax = min(tmax, t2)
        if tmin > tmax:
            return None
    if abs(dy) < 1e-9:
        if oy < ymin or oy > ymax:
            return None
    else:
        t1 = (ymin - oy) / dy
        t2 = (ymax - oy) / dy
        if t1 > t2:
            t1, t2 = t2, t1
        tmin = max(tmin, t1)
        tmax = min(tmax, t2)
        if tmin > tmax:
            return None
    return tmin if tmin >= 0 else (tmax if tmax >= 0 else None)


class SimLidarNode(Node):
    def __init__(self):
        super().__init__("sim_lidar_node")
        self.declare_parameter("geometry_file", "")
        self.declare_parameter("num_beams", 360)
        self.declare_parameter("range_min", 0.12)
        self.declare_parameter("range_max", 20.0)
        self.declare_parameter("scan_rate", 10.0)
        self.declare_parameter("noise_std", 0.0)

        geom_file = self.get_parameter("geometry_file").value
        if not geom_file:
            geom_file = get_package_share_directory("patrol_sim") + "/config/world_geometry.yaml"
        with open(geom_file, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        self.rects = [(o["xmin"], o["xmax"], o["ymin"], o["ymax"]) for o in data["obstacles"]]
        spawn = data.get("robot_spawn", {"x": 0.0, "y": 0.0, "yaw": 0.0})
        self.spawn_x = float(spawn["x"])
        self.spawn_y = float(spawn["y"])
        self.spawn_yaw = float(spawn.get("yaw", 0.0))
        self.spawn_cos = math.cos(self.spawn_yaw)
        self.spawn_sin = math.sin(self.spawn_yaw)

        self.n = int(self.get_parameter("num_beams").value)
        self.rmin = float(self.get_parameter("range_min").value)
        self.rmax = float(self.get_parameter("range_max").value)
        rate = float(self.get_parameter("scan_rate").value)

        self.pose = None
        self.create_subscription(Odometry, "/odom", self.odom_cb, 20)
        qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.RELIABLE)
        self.pub = self.create_publisher(LaserScan, "/scan", qos)
        self.timer = self.create_timer(1.0 / rate, self.publish_scan)
        self.get_logger().info(f"sim_lidar_node ready: {len(self.rects)} obstacles, {self.n} beams @ {rate} Hz")

    def odom_cb(self, msg: Odometry):
        p = msg.pose.pose.position
        yaw = yaw_from_quaternion(msg.pose.pose.orientation)
        # odom frame origin = robot spawn pose; convert to world frame
        wx = self.spawn_x + self.spawn_cos * p.x - self.spawn_sin * p.y
        wy = self.spawn_y + self.spawn_sin * p.x + self.spawn_cos * p.y
        self.pose = (wx, wy, yaw + self.spawn_yaw)

    def publish_scan(self):
        if self.pose is None:
            return
        ox, oy, yaw = self.pose
        n = self.n
        angle_min = -math.pi
        angle_inc = 2.0 * math.pi / n
        ranges = []
        for i in range(n):
            a = yaw + angle_min + i * angle_inc
            dx, dy = math.cos(a), math.sin(a)
            best = self.rmax
            for rect in self.rects:
                t = ray_rect(ox, oy, dx, dy, rect, best)
                if t is not None and self.rmin < t < best:
                    best = t
            ranges.append(best if best < self.rmax else float("inf"))
        scan = LaserScan()
        scan.header.stamp = self.get_clock().now().to_msg()
        scan.header.frame_id = "lidar_link"
        scan.angle_min = angle_min
        scan.angle_max = math.pi - angle_inc
        scan.angle_increment = angle_inc
        scan.time_increment = 0.0
        scan.scan_time = 0.1
        scan.range_min = self.rmin
        scan.range_max = self.rmax
        scan.ranges = ranges
        self.pub.publish(scan)


def main(args=None):
    rclpy.init(args=args)
    node = SimLidarNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
