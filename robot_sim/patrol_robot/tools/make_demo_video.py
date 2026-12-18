#!/usr/bin/env python3
"""把演示录屏帧序列合成为 MP4（延时视频），并在左上角叠加说明文字。

用法：python3 tools/make_demo_video.py <frames_dir> <out.mp4> [fps=8] [caption]
"""
import os
import sys

import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX


def main():
    frames_dir = sys.argv[1]
    out = sys.argv[2]
    fps = float(sys.argv[3]) if len(sys.argv) > 3 else 8.0
    caption = sys.argv[4] if len(sys.argv) > 4 else "巡检机器人 · 仿真巡检演示（延时）"
    files = sorted(f for f in os.listdir(frames_dir) if f.lower().endswith((".jpg", ".png")))
    if not files:
        print("no frames")
        return 1
    first = cv2.imread(os.path.join(frames_dir, files[0]))
    h, w = first.shape[:2]
    vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i, name in enumerate(files):
        img = cv2.imread(os.path.join(frames_dir, name))
        if img is None:
            continue
        if img.shape[1] != w or img.shape[0] != h:
            img = cv2.resize(img, (w, h))
        # 左上角说明 + 进度
        cv2.rectangle(img, (0, 0), (w, 46), (18, 22, 30), -1)
        cv2.putText(img, caption, (16, 31), FONT, 0.7, (230, 235, 240), 2, cv2.LINE_AA)
        cv2.putText(img, f"{i + 1}/{len(files)}", (w - 130, 31), FONT, 0.6, (120, 200, 255), 1, cv2.LINE_AA)
        vw.write(img)
    vw.release()
    print(f"video written: {out}  frames={len(files)}  fps={fps}  duration={len(files) / fps:.1f}s  size={os.path.getsize(out) / 1024:.0f}KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
