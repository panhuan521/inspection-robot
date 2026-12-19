#!/usr/bin/env python3
"""巡检机器人 虚拟相机节点（轻量 CPU 光栅化渲染器）。

背景：无 GPU 虚拟机中 Gazebo ogre2 相机传感器渲染极慢（约 3 s/帧），且车体转向后
视角会异常朝向地面，无法用于实时巡检识别。本节点直接解析 factory.sdf 中的几何体
（box / cylinder / plane + 材质颜色），以针孔相机模型 + 画家算法在 CPU 上渲染
高分辨率 RGB 图像（默认 960x720）并发布到 /camera/image_compressed（JPEG），
供 vision_node 识别与监控大屏显示。

渲染输入：/odom（机器人位姿，odom 系原点=出生点/充电桩），换算到世界系后放置相机。
"""
import math
import os
import time
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import rclpy
from ament_index_python.packages import get_package_share_directory
from nav_msgs.msg import Odometry
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage

SUN_DIR = np.array([0.25, -0.15, 1.0])
SUN_DIR = SUN_DIR / np.linalg.norm(SUN_DIR)
SUN_COLOR = np.array([1.0, 0.98, 0.94])


def strip_ns(tag):
    return tag.split("}")[-1]


def parse_pose(elem):
    p = None
    for ch in elem:
        if strip_ns(ch.tag) == "pose" and ch.text:
            p = ch
    if p is None:
        return np.zeros(3), np.zeros(3)
    v = [float(x) for x in p.text.replace(",", " ").split()]
    if len(v) < 6:
        return np.array(v[:3]), np.zeros(3)
    return np.array(v[:3]), np.array(v[3:6])


def rpy_matrix(r, p, y):
    cr, sr = math.cos(r), math.sin(r)
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(y), math.sin(y)
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return rz @ ry @ rx


def pose_matrix(xyz, rpy):
    T = np.eye(4)
    T[:3, :3] = rpy_matrix(*rpy)
    T[:3, 3] = xyz
    return T


def parse_material(visual):
    mat = {"ambient": np.array([0.5, 0.5, 0.5]), "diffuse": np.array([0.5, 0.5, 0.5]),
           "emissive": np.zeros(3)}
    for ch in visual:
        if strip_ns(ch.tag) != "material":
            continue
        for sub in ch:
            k = strip_ns(sub.tag)
            if k in mat and sub.text:
                v = [float(x) for x in sub.text.split()]
                if len(v) >= 3:
                    mat[k] = np.array(v[:3])
    return mat


def shade(mat, normal):
    lam = max(0.0, float(np.dot(normal, SUN_DIR)))
    c = 0.72 * mat["ambient"] + 0.80 * mat["diffuse"] * lam * SUN_COLOR + mat["emissive"]
    return np.clip(c, 0.0, 1.0)


class VirtualCamera(Node):
    def __init__(self):
        super().__init__("virtual_camera")
        pkg = get_package_share_directory("patrol_sim")
        self.declare_parameter("world_file", os.path.join(pkg, "worlds", "factory.sdf"))
        self.declare_parameter("spawn_x", -7.8)
        self.declare_parameter("spawn_y", -4.55)
        self.declare_parameter("rate", 10.0)
        self.declare_parameter("width", 960)
        self.declare_parameter("height", 720)
        self.declare_parameter("hfov", 1.10)
        self.declare_parameter("cam_forward", 0.41)
        self.declare_parameter("cam_height", 0.60)

        self.spawn = (float(self.get_parameter("spawn_x").value), float(self.get_parameter("spawn_y").value))
        self.W = int(self.get_parameter("width").value)
        self.H = int(self.get_parameter("height").value)
        self.hfov = float(self.get_parameter("hfov").value)
        self.f = (self.W / 2.0) / math.tan(self.hfov / 2.0)
        self.cam_fwd = float(self.get_parameter("cam_forward").value)
        self.cam_h = float(self.get_parameter("cam_height").value)

        (self.corners, self.normals, self.colors, self.counts,
         self.groups, self.centroids) = self.load_scene(self.get_parameter("world_file").value)
        self._ngroups = int(self.groups.max()) + 1 if len(self.groups) else 0
        self.face_depth = np.zeros(len(self.corners))
        self._last_img = None
        self._last_t = 0.0
        self._last_pose = (1e9, 1e9, 1e9)
        self.get_logger().info(f"scene loaded: {len(self.corners)} faces, {self._ngroups} models")

        self.pose = (0.0, 0.0, 0.0)     # odom x, y, yaw
        self.create_subscription(Odometry, "/odom", self.odom_cb, 20)
        self.pub = self.create_publisher(CompressedImage, "/camera/image_compressed", 4)
        self.create_timer(1.0 / float(self.get_parameter("rate").value), self.render_and_publish)
        self.get_logger().info(f"virtual_camera ready: {self.W}x{self.H} @ {self.get_parameter('rate').value} Hz")

    # ------------------------------------------------------------------ scene
    def load_scene(self, path):
        tree = ET.parse(path)
        root = tree.getroot()
        corners, normals, colors, counts, groups = [], [], [], [], []
        gid = 0
        for model in root.iter():
            if strip_ns(model.tag) != "model":
                continue
            gid += 1
            m_xyz, m_rpy = parse_pose(model)
            M_model = pose_matrix(m_xyz, m_rpy)
            for link in model:
                if strip_ns(link.tag) != "link":
                    continue
                l_xyz, l_rpy = parse_pose(link)
                M_link = M_model @ pose_matrix(l_xyz, l_rpy)
                for visual in link:
                    if strip_ns(visual.tag) != "visual":
                        continue
                    v_xyz, v_rpy = parse_pose(visual)
                    M = M_link @ pose_matrix(v_xyz, v_rpy)
                    geom = None
                    for ch in visual:
                        if strip_ns(ch.tag) == "geometry":
                            geom = ch
                    if geom is None:
                        continue
                    mat = parse_material(visual)
                    for g in geom:
                        kind = strip_ns(g.tag)
                        if kind == "box":
                            size = [float(x) for x in g[0].text.split()]
                            self._add_box(M, size, mat, corners, normals, colors, counts, groups, gid)
                        elif kind == "cylinder":
                            rad = length = None
                            for c in g:
                                k = strip_ns(c.tag)
                                if k == "radius":
                                    rad = float(c.text)
                                elif k == "length":
                                    length = float(c.text)
                            if rad and length:
                                self._add_cylinder(M, rad, length, mat, corners, normals, colors, counts, groups, gid)
                        elif kind == "plane":
                            normal = [0, 0, 1]
                            size = [10, 10]
                            for c in g:
                                k = strip_ns(c.tag)
                                if k == "normal":
                                    normal = [float(x) for x in c.text.split()]
                                elif k == "size":
                                    size = [float(x) for x in c.text.split()]
                            self._add_plane(M, normal, size, mat, corners, normals, colors, counts, groups, gid)
        # 不同面顶点数不同（四边形 / 圆柱端面 N 边形），统一补齐到最大顶点数。
        # 注意：必须用该面自身的质心填充，否则填充点会拉偏质心 -> 深度排序错乱
        # （天花板/地面会被误判为最近面而盖住配电柜面板）。
        kmax = max(len(c) for c in corners)
        padded = []
        for c in corners:
            if len(c) < kmax:
                cen = c.mean(axis=0, keepdims=True)
                pad = np.repeat(cen, kmax - len(c), axis=0)
                c = np.vstack([c, pad])
            padded.append(c)
        return (np.array(padded, dtype=np.float64), np.array(normals, dtype=np.float64),
                np.array(colors, dtype=np.uint8), np.array(counts, dtype=np.int32),
                np.array(groups, dtype=np.int32),
                np.array(padded, dtype=np.float64).mean(axis=1))

    def _emit_face(self, pts_world, normal_world, mat, corners, normals, colors, counts, groups, gid):
        n = normal_world / (np.linalg.norm(normal_world) + 1e-9)
        corners.append(pts_world)
        normals.append(n)
        colors.append((shade(mat, n) * 255).astype(np.uint8))
        counts.append(len(pts_world))
        groups.append(gid)

    def _add_box(self, M, size, mat, corners, normals, colors, counts, groups, gid):
        sx, sy, sz = size[0] / 2.0, size[1] / 2.0, size[2] / 2.0
        R = M[:3, :3]
        t = M[:3, 3]
        # 6 faces: (axis, sign)
        for axis in range(3):
            for sign in (-1.0, 1.0):
                n_local = np.zeros(3)
                n_local[axis] = sign
                if axis == 0:
                    pts = [[sign * sx, -sy, -sz], [sign * sx, sy, -sz], [sign * sx, sy, sz], [sign * sx, -sy, sz]]
                elif axis == 1:
                    pts = [[-sx, sign * sy, -sz], [sx, sign * sy, -sz], [sx, sign * sy, sz], [-sx, sign * sy, sz]]
                else:
                    pts = [[-sx, -sy, sign * sz], [sx, -sy, sign * sz], [sx, sy, sign * sz], [-sx, sy, sign * sz]]
                pts_w = (R @ np.array(pts).T).T + t
                n_w = R @ n_local
                self._emit_face(pts_w, n_w, mat, corners, normals, colors, counts, groups, gid)

    def _add_cylinder(self, M, radius, length, mat, corners, normals, colors, counts, groups, gid, seg=10):
        R = M[:3, :3]
        t = M[:3, 3]
        h = length / 2.0
        ang = np.linspace(0, 2 * math.pi, seg + 1)
        ring = np.stack([radius * np.cos(ang), radius * np.sin(ang)], axis=1)
        # side faces
        for i in range(seg):
            p0 = np.array([ring[i, 0], ring[i, 1], -h])
            p1 = np.array([ring[i + 1, 0], ring[i + 1, 1], -h])
            p2 = np.array([ring[i + 1, 0], ring[i + 1, 1], h])
            p3 = np.array([ring[i, 0], ring[i, 1], h])
            mid = (ang[i] + ang[i + 1]) / 2.0
            n_local = np.array([math.cos(mid), math.sin(mid), 0.0])
            pts_w = (R @ np.array([p0, p1, p2, p3]).T).T + t
            self._emit_face(pts_w, R @ n_local, mat, corners, normals, colors, counts, groups, gid)
        # caps (convex polygon -> fan into triangles? 保持凸多边形一次填充)
        for sign in (-1.0, 1.0):
            z = sign * h
            pts = np.array([[radius * math.cos(a), radius * math.sin(a), z] for a in ang[:-1]])
            pts_w = (R @ pts.T).T + t
            n_local = np.array([0.0, 0.0, sign])
            corners.append(pts_w)
            normals.append(R @ n_local)
            colors.append((shade(mat, R @ n_local) * 255).astype(np.uint8))
            counts.append(len(pts_w))
            groups.append(gid)

    def _add_plane(self, M, normal, size, mat, corners, normals, colors, counts, groups, gid):
        # 仅支持 z 向上的地面平面
        sx, sy = size[0] / 2.0, size[1] / 2.0
        R = M[:3, :3]
        t = M[:3, 3]
        pts = np.array([[-sx, -sy, 0.0], [sx, -sy, 0.0], [sx, sy, 0.0], [-sx, sy, 0.0]])
        pts_w = (R @ pts.T).T + t
        n_w = R @ np.array(normal, dtype=np.float64)
        self._emit_face(pts_w, n_w, mat, corners, normals, colors, counts, groups, gid)

    # ------------------------------------------------------------------ render
    def odom_cb(self, msg):
        p = msg.pose.pose
        q = p.orientation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
        self.pose = (p.position.x, p.position.y, yaw)

    @staticmethod
    def clip_near(xc, yc, zc, near=0.06):
        """Sutherland-Hodgman 近平面裁剪（相机系 z >= near）。"""
        out = []
        n = len(xc)
        for i in range(n):
            ax, ay, az = xc[i], yc[i], zc[i]
            bx, by, bz = xc[(i + 1) % n], yc[(i + 1) % n], zc[(i + 1) % n]
            ain = az >= near
            bin_ = bz >= near
            if ain:
                out.append((ax, ay, az))
            if ain != bin_:
                t = (near - az) / (bz - az)
                out.append((ax + t * (bx - ax), ay + t * (by - ay), near))
        return out

    def render(self):
        ox, oy, yaw = self.pose
        wx, wy = self.spawn[0] + ox, self.spawn[1] + oy
        cy_, sy_ = math.cos(yaw), math.sin(yaw)
        fwd = np.array([cy_, sy_, 0.0])
        right = np.array([sy_, -cy_, 0.0])
        up = np.array([0.0, 0.0, 1.0])
        C = np.array([wx + self.cam_fwd * cy_, wy + self.cam_fwd * sy_, self.cam_h])

        V = self.corners - C                      # (N,K,3)
        zc = V @ fwd                              # (N,K)
        xc = V @ right
        yc = V @ up
        centroids = self.centroids
        facing = np.einsum("ij,ij->i", self.normals, centroids - C) < 0.0
        valid = facing & (zc.max(axis=1) > 0.06)
        idxs = np.nonzero(valid)[0]
        self.face_depth[:] = zc.mean(axis=1)

        img = np.empty((self.H, self.W, 3), dtype=np.uint8)
        img[:] = (26, 22, 20)
        if len(idxs) == 0:
            return img
        depth = zc[idxs].mean(axis=1)
        # 排序：模型组之间按“组质心深度”由远及近；同组内按 SDF 声明顺序（底板先、贴花后），
        # 避免斜视角下共面贴花与底板深度次序颠倒被遮挡。
        gd = np.zeros(self._ngroups)
        gcnt = np.zeros(self._ngroups)
        np.add.at(gd, self.groups[idxs], depth)
        np.add.at(gcnt, self.groups[idxs], 1.0)
        gd = np.where(gcnt > 0, gd / np.maximum(gcnt, 1.0), 0.0)
        face_gd = gd[self.groups[idxs]]
        order = idxs[np.lexsort((idxs, -face_gd))]
        near = 0.06
        for i in order:
            k = int(self.counts[i])
            poly_cam = self.clip_near(xc[i, :k], yc[i, :k], zc[i, :k], near)
            if len(poly_cam) < 3:
                continue
            pc = np.asarray(poly_cam, dtype=np.float64)
            pts = np.empty((len(pc), 2), dtype=np.float64)
            pts[:, 0] = self.W / 2.0 + self.f * pc[:, 0] / pc[:, 2]
            pts[:, 1] = self.H / 2.0 - self.f * pc[:, 1] / pc[:, 2]
            if not np.all(np.isfinite(pts)):
                continue
            pts[:, 0] = np.clip(pts[:, 0], -6000, self.W + 6000)
            pts[:, 1] = np.clip(pts[:, 1], -6000, self.H + 6000)
            poly = np.round(pts).astype(np.int32).reshape(-1, 1, 2)
            col = self.colors[i]
            fog = float(np.clip(1.0 - (self.face_depth[i] - 6.0) / 26.0, 0.72, 1.0))
            if fog < 0.999:
                col = np.clip(col * fog, 0, 255).astype(np.uint8)
            bgr = (int(col[2]), int(col[1]), int(col[0]))
            x0, y0 = pts.min(axis=0)
            x1, y1 = pts.max(axis=0)
            line = cv2.LINE_AA if (x1 - x0) * (y1 - y0) < 6000 else cv2.LINE_8
            cv2.fillPoly(img, [poly], bgr, lineType=line)
        return img

    def render_and_publish(self):
        now = time.time()
        moved = (abs(self.pose[0] - self._last_pose[0]) > 0.008
                 or abs(self.pose[1] - self._last_pose[1]) > 0.008
                 or abs(self.pose[2] - self._last_pose[2]) > 0.012)
        if self._last_img is not None and not moved and (now - self._last_t) < 0.45:
            img = self._last_img
        else:
            img = self.render()
            self._last_img = img
            self._last_t = now
            self._last_pose = self.pose
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            return
        msg = CompressedImage()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "camera_link"
        msg.format = "jpeg"
        msg.data = buf.tobytes()
        self.pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = VirtualCamera()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
