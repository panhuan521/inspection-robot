#!/usr/bin/env python3
"""Offline recognition test: run vision_node's inspectors on saved snapshots.

Usage: test_vision.py <point_id> <image.jpg> [<point_id> <image.jpg> ...]
Annotated outputs are written to /tmp/ann_<point>_<task>.jpg
"""
import sys
import cv2
import rclpy
from patrol_sim.vision_node import VisionNode


def main():
    rclpy.init()
    node = VisionNode()
    args = sys.argv[1:]
    for i in range(0, len(args), 2):
        pid, path = args[i], args[i + 1]
        bgr = cv2.imread(path)
        if bgr is None:
            print("cannot read", path)
            continue
        point = node.points[pid]
        for task in point.get("tasks", []):
            spec = point.get(task, {})
            fn = {"pointer_meter": "inspect_pointer", "digital_meter": "inspect_digital",
              "indicator_lights": "inspect_lights", "thermal": "inspect_thermal"}[task]
            item, ann = getattr(node, fn)(bgr, spec)
            out = f"/tmp/ann_{pid}_{task}.jpg"
            cv2.imwrite(out, ann)
            print(f"[{pid}/{task}] value={item.get('value')} text={item.get('value_text')} "
                  f"status={item.get('status')} conf={item.get('confidence')} detail={item.get('detail')} "
                  f"extra={item.get('extra')}")
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
