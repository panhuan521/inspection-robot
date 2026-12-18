# 视觉识别回归测试报告

- 生成时间：2026-12-17 21:31:28
- 样本总数：65，通过：65，通过率：100.0%

## 分组汇总

| 分组 | 样本数 | 通过 | 通过率 |
|---|---|---|---|
| A-标准停位 | 5 | 5 | 100.0% |
| B-位姿扰动 | 25 | 25 | 100.0% |
| C-图像退化 | 35 | 35 | 100.0% |

## 失败明细

无失败样本。

## 全量样本明细

| 分组 | 样本 | 点位 | 结果 | 识别输出 |
|---|---|---|---|---|
| A-标准停位 | P1 标准停位 | P1 | 通过 | pointer_meter=11.35✓; indicator_lights=绿/绿/绿✓ |
| A-标准停位 | P2 标准停位 | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| A-标准停位 | P3 标准停位 | P3 | 通过 | thermal=83.9✓ |
| A-标准停位 | P4 标准停位 | P4 | 通过 | pointer_meter=0.42✓ |
| A-标准停位 | P5 标准停位 | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| B-位姿扰动 | P1 扰动#1 (dx=+0.12,dy=+0.00,dyaw=+0.00) | P1 | 通过 | pointer_meter=11.41✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P1 扰动#2 (dx=-0.12,dy=+0.00,dyaw=+0.00) | P1 | 通过 | pointer_meter=11.37✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P1 扰动#3 (dx=+0.00,dy=+0.12,dyaw=+0.15) | P1 | 通过 | pointer_meter=11.36✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P1 扰动#4 (dx=+0.00,dy=-0.12,dyaw=-0.15) | P1 | 通过 | pointer_meter=11.36✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P1 扰动#5 (dx=+0.10,dy=+0.10,dyaw=+0.20) | P1 | 通过 | pointer_meter=11.36✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P2 扰动#1 (dx=+0.12,dy=+0.00,dyaw=+0.00) | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P2 扰动#2 (dx=-0.12,dy=+0.00,dyaw=+0.00) | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P2 扰动#3 (dx=+0.00,dy=+0.12,dyaw=+0.15) | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P2 扰动#4 (dx=+0.00,dy=-0.12,dyaw=-0.15) | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P2 扰动#5 (dx=+0.10,dy=+0.10,dyaw=+0.20) | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| B-位姿扰动 | P3 扰动#1 (dx=+0.12,dy=+0.00,dyaw=+0.00) | P3 | 通过 | thermal=83.9✓ |
| B-位姿扰动 | P3 扰动#2 (dx=-0.12,dy=+0.00,dyaw=+0.00) | P3 | 通过 | thermal=84.2✓ |
| B-位姿扰动 | P3 扰动#3 (dx=+0.00,dy=+0.12,dyaw=+0.15) | P3 | 通过 | thermal=83.9✓ |
| B-位姿扰动 | P3 扰动#4 (dx=+0.00,dy=-0.12,dyaw=-0.15) | P3 | 通过 | thermal=83.9✓ |
| B-位姿扰动 | P3 扰动#5 (dx=+0.10,dy=+0.10,dyaw=+0.20) | P3 | 通过 | thermal=83.9✓ |
| B-位姿扰动 | P4 扰动#1 (dx=+0.12,dy=+0.00,dyaw=+0.00) | P4 | 通过 | pointer_meter=0.42✓ |
| B-位姿扰动 | P4 扰动#2 (dx=-0.12,dy=+0.00,dyaw=+0.00) | P4 | 通过 | pointer_meter=0.42✓ |
| B-位姿扰动 | P4 扰动#3 (dx=+0.00,dy=+0.12,dyaw=+0.15) | P4 | 通过 | pointer_meter=0.42✓ |
| B-位姿扰动 | P4 扰动#4 (dx=+0.00,dy=-0.12,dyaw=-0.15) | P4 | 通过 | pointer_meter=0.42✓ |
| B-位姿扰动 | P4 扰动#5 (dx=+0.10,dy=+0.10,dyaw=+0.20) | P4 | 通过 | pointer_meter=0.42✓ |
| B-位姿扰动 | P5 扰动#1 (dx=+0.12,dy=+0.00,dyaw=+0.00) | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| B-位姿扰动 | P5 扰动#2 (dx=-0.12,dy=+0.00,dyaw=+0.00) | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| B-位姿扰动 | P5 扰动#3 (dx=+0.00,dy=+0.12,dyaw=+0.15) | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| B-位姿扰动 | P5 扰动#4 (dx=+0.00,dy=-0.12,dyaw=-0.15) | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| B-位姿扰动 | P5 扰动#5 (dx=+0.10,dy=+0.10,dyaw=+0.20) | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P1 退化[bright_down] | P1 | 通过 | pointer_meter=11.28✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[bright_up] | P1 | 通过 | pointer_meter=11.35✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[blur] | P1 | 通过 | pointer_meter=11.35✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[jpeg55] | P1 | 通过 | pointer_meter=11.31✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[rot_pos] | P1 | 通过 | pointer_meter=11.28✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[rot_neg] | P1 | 通过 | pointer_meter=11.44✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P1 退化[noise] | P1 | 通过 | pointer_meter=11.37✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[bright_down] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[bright_up] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[blur] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[jpeg55] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[rot_pos] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[rot_neg] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P2 退化[noise] | P2 | 通过 | digital_meter=245.6✓; indicator_lights=绿/绿/绿✓ |
| C-图像退化 | P3 退化[bright_down] | P3 | 通过 | thermal=83.9✓ |
| C-图像退化 | P3 退化[bright_up] | P3 | 通过 | thermal=78.1✓ |
| C-图像退化 | P3 退化[blur] | P3 | 通过 | thermal=83.9✓ |
| C-图像退化 | P3 退化[jpeg55] | P3 | 通过 | thermal=88.0✓ |
| C-图像退化 | P3 退化[rot_pos] | P3 | 通过 | thermal=83.9✓ |
| C-图像退化 | P3 退化[rot_neg] | P3 | 通过 | thermal=83.9✓ |
| C-图像退化 | P3 退化[noise] | P3 | 通过 | thermal=88.4✓ |
| C-图像退化 | P4 退化[bright_down] | P4 | 通过 | pointer_meter=0.42✓ |
| C-图像退化 | P4 退化[bright_up] | P4 | 通过 | pointer_meter=0.42✓ |
| C-图像退化 | P4 退化[blur] | P4 | 通过 | pointer_meter=0.42✓ |
| C-图像退化 | P4 退化[jpeg55] | P4 | 通过 | pointer_meter=0.42✓ |
| C-图像退化 | P4 退化[rot_pos] | P4 | 通过 | pointer_meter=0.41✓ |
| C-图像退化 | P4 退化[rot_neg] | P4 | 通过 | pointer_meter=0.43✓ |
| C-图像退化 | P4 退化[noise] | P4 | 通过 | pointer_meter=0.42✓ |
| C-图像退化 | P5 退化[bright_down] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[bright_up] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[blur] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[jpeg55] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[rot_pos] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[rot_neg] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
| C-图像退化 | P5 退化[noise] | P5 | 通过 | digital_meter=398.2✓; indicator_lights=绿/红/绿✓ |
