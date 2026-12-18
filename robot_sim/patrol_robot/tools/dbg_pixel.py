#!/usr/bin/env python3
"""Debug: list faces covering a given pixel at a given pose."""
import sys, math
import numpy as np
import rclpy
from patrol_sim.virtual_camera_node import VirtualCamera

rclpy.init()
node = VirtualCamera()
ox, oy, yaw = 2.62, 5.45, 0.0
px, py = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (320.0, 100.0)
wx, wy = node.spawn[0] + ox, node.spawn[1] + oy
cy_, sy_ = math.cos(yaw), math.sin(yaw)
fwd = np.array([cy_, sy_, 0.0]); right = np.array([sy_, -cy_, 0.0]); up = np.array([0, 0, 1.0])
C = np.array([wx + node.cam_fwd * cy_, wy + node.cam_fwd * sy_, node.cam_h])
V = node.corners - C
zc = V @ fwd; xc = V @ right; yc = V @ up
centroids = node.corners.mean(axis=1)
facing = np.einsum("ij,ij->i", node.normals, centroids - C) < 0.0
rows = []
for i in np.nonzero(facing)[0]:
    if zc[i].max() <= 0.06:
        continue
    poly = node.clip_near(xc[i], yc[i], zc[i], 0.06)
    if len(poly) < 3:
        continue
    pts = np.array([[node.W/2 + node.f*p[0]/p[2], node.H/2 - node.f*p[1]/p[2]] for p in poly])
    # point-in-polygon
    inside = False
    n = len(pts)
    for k in range(n):
        x1, y1 = pts[k]; x2, y2 = pts[(k+1) % n]
        if (y1 > py) != (y2 > py) and px < (x2-x1)*(py-y1)/(y2-y1+1e-12)+x1:
            inside = not inside
    if inside:
        rows.append((zc[i].mean(), i, node.colors[i], pts.min(axis=0), pts.max(axis=0)))
rows.sort(reverse=True)
print("faces covering pixel", px, py, "sorted far->near:")
for d, i, col, mn, mx in rows:
    print(f"  depth={d:6.2f} idx={i:4d} col={tuple(int(c) for c in col)} bbox=({mn[0]:.0f},{mn[1]:.0f})-({mx[0]:.0f},{mx[1]:.0f}) n={node.normals[i].round(2)} cen={centroids[i].round(2)}")
node.destroy_node(); rclpy.shutdown()
