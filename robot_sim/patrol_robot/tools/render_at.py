#!/usr/bin/env python3
"""Offline render check: render one frame of the virtual camera at a given odom pose.

Usage: render_at.py <odom_x> <odom_y> <yaw> <out.jpg> [cam_forward] [cam_height] [hfov]
"""
import sys
import cv2
import rclpy
from patrol_sim.virtual_camera_node import VirtualCamera


def main():
    ox, oy, yaw = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    out = sys.argv[4]
    args = []
    if len(sys.argv) > 5:
        args += ["--ros-args", "-p", f"cam_forward:={sys.argv[5]}"]
    if len(sys.argv) > 6:
        args += ["-p", f"cam_height:={sys.argv[6]}"]
    if len(sys.argv) > 7:
        args += ["-p", f"hfov:={sys.argv[7]}"]
    rclpy.init(args=args or None)
    node = VirtualCamera()
    node.pose = (ox, oy, yaw)
    img = node.render()
    cv2.imwrite(out, img)
    print("written", out, img.shape, "mean", float(img.mean()))
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
