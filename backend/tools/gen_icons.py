# -*- coding: utf-8 -*-
"""
生成小程序 TabBar 图标（纯标准库 PNG 像素绘制）
运行: python tools/gen_icons.py
输出: miniprogram/images/*.png
"""
import struct
import zlib
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent.parent / "miniprogram" / "images"
GRID = 24          # 逻辑网格
G = 3              # 缩放倍数
SIZE = GRID * G    # 81
OFF = (SIZE - GRID * G) // 2

GRAY = (156, 163, 175, 255)    # #9CA3AF 未选中
BLUE = (43, 127, 255, 255)     # #2B7FFF 选中
TRANSPARENT = (0, 0, 0, 0)


def make_png(pixels: list) -> bytes:
    def chunk(typ: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return c

    raw = b""
    for row in pixels:
        raw += b"\x00" + b"".join(struct.pack("4B", *p) for p in row)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def grid(shape, color) -> bytes:
    """shape: (gx, gy) -> bool，按逻辑网格绘制并 3 倍缩放"""
    pixels = [[TRANSPARENT] * SIZE for _ in range(SIZE)]
    for gy in range(GRID):
        for gx in range(GRID):
            if shape(gx, gy):
                for dx in range(G):
                    for dy in range(G):
                        pixels[OFF + gy * G + dy][OFF + gx * G + dx] = color
    return make_png(pixels)


# ---------- 图形定义（gx, gy ∈ 0..23） ----------

def rect(x0, y0, x1, y1):
    """矩形区域 [x0,x1) x [y0,y1)"""
    def shape(gx, gy):
        return x0 <= gx < x1 and y0 <= gy < y1
    return shape


def tri(x0, y0, half):
    """等腰三角 (顶点 (x0,y0)，底半宽 half)"""
    def shape(gx, gy):
        if gy < y0 or gy > y0 + half:
            return False
        d = gy - y0
        return (x0 - d) <= gx <= (x0 + d)
    return shape


def circle(cx, cy, r):
    def shape(gx, gy):
        return (gx - cx) ** 2 + (gy - cy) ** 2 <= r * r
    return shape


def union(*shapes):
    def shape(gx, gy):
        return any(s(gx, gy) for s in shapes)
    return shape


def subtract(base, *holes):
    def shape(gx, gy):
        if not base(gx, gy):
            return False
        return not any(h(gx, gy) for h in holes)
    return shape


# 首页: 屋顶三角 + 房身，门镂空
home = subtract(
    union(tri(12, 3, 9), rect(4, 11, 20, 20)),
    rect(9, 14, 15, 20),
)

# 随手拍: 相机主体 + 顶部凸起，镜头为实心圆（外圈由主体镂空形成）
camera = subtract(
    union(rect(2, 7, 22, 19), rect(9, 4, 15, 7)),
    circle(12, 13, 5),
)
camera_lens_circle = circle(12, 13, 5)   # 镜头实心
camera = union(subtract(union(rect(2, 7, 22, 19), rect(9, 4, 15, 7)), circle(12, 13, 5)), circle(12, 13, 2))
camera = subtract(
    union(rect(2, 7, 22, 19), rect(9, 4, 15, 7)),
    circle(12, 13, 4),
)
camera = union(camera, circle(12, 13, 2))

# 我的: 圆头 + 半圆身
person = union(circle(12, 7, 4), circle(12, 16, 7))
person = subtract(union(circle(12, 7, 4), circle(12, 16, 7)), rect(0, 16, 24, 24))

icons = {
    "home.png": home,
    "report.png": camera,
    "user.png": person,
}

OUT_DIR.mkdir(parents=True, exist_ok=True)
for name, shape in icons.items():
    (OUT_DIR / name).write_bytes(grid(shape, GRAY))
    active_name = name.replace(".png", "-active.png")
    (OUT_DIR / active_name).write_bytes(grid(shape, BLUE))
    print(f"生成 {name} / {active_name}")
print("图标生成完成 ->", OUT_DIR)
