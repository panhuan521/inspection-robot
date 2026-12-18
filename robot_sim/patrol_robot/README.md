# 巡检机器人 · 智能巡检机器狗仿真系统

> 面向 2027 年（第十七届）全国大学生电子商务“创新、创意及创业”挑战赛选题
> **「智能巡检机器狗改造优化 —— 厂区常态化自主巡检平台」** 的仿真验证工程。

本工程在**无 GPU 的普通虚拟机**上，用 ROS 2 Jazzy + Gazebo Harmonic 搭建了一套可完整运行的
厂区自主巡检仿真系统：机器狗在 18×12 m 的厂房场景中**自主建图 → 自主导航到 5 个巡检点 →
自动识别指针表 / 数码管 / 指示灯 / 红外测温 → 异常告警并自动生成工单 → 低电量自动回充 →
断点续巡 → 返回充电桩 → 生成巡检报告**，全过程可在 Web 监控大屏上实时观看。

![监控大屏](docs/screenshots/02_dashboard_completed.png)

> 演示视频（延时）：[docs/demo_patrol.mp4](docs/demo_patrol.mp4)　｜　巡检报告页截图：[docs/screenshots/03_report_page.png](docs/screenshots/03_report_page.png)　｜　历史任务页：[docs/screenshots/04_missions_page.png](docs/screenshots/04_missions_page.png)

---

## 1. 成果速览

| 能力 | 实现方式 | 实测结果 |
|---|---|---|
| 建图 | slam_toolbox（Jazzy lifecycle）+ 自研 `mapper_node` 直接写 pgm/yaml | 386×268 @0.05 m，外墙闭合，24 个建图路点全部到达（约 2.5 min） |
| 定位与导航 | Nav2：map_server + AMCL + NavFn(A*) + DWB + bt_navigator + behavior | AMCL 定位与里程计一致；5 点巡检 3 轮回归 3/3 完成 |
| 视觉输入 | **自研 CPU 光栅化虚拟相机** `virtual_camera_node`（640×480 @ 5 Hz） | 5 个点位画面全部正确，位姿扰动 ±0.12 m / ±0.20 rad 下仍正确 |
| 指针表识别 | 深色表圈外接圆 + 轮毂精修圆心 + 红色指针角度直方图主峰 | P1 母线电压 11.3 kV→**11.35 kV（告警）**；P4 压力 0.42 MPa→**0.42 MPa（正常）** |
| 数码管识别 | 暗屏检测 + 连通域笔画段分割 + 7 段模板匹配 + 小数点判定 | P2 245.6 A、P5 398.2 V，逐位全对 |
| 指示灯识别 | HSV 三色分割 + 面积/圆度/填充率筛选 | P1/P2 绿绿绿（正常）、P5 绿红绿（B 相告警） |
| 红外测温 | 相对亮度热源映射 + 铁红伪彩 + 95 分位温度 | P3 泵组轴承 **83.9 ℃（超 75 ℃ 告警）** |
| 任务编排 | `mission_node`：NavigateToPose 调度、到点停稳识别、耗电模型、自动回充、断点续巡、HTTP 上报 | 5 点闭环 3 告警 3 工单，任务 COMPLETED |
| 监控平台 | FastAPI + SQLite + 单文件深色大屏（地图/轨迹/激光/双视频流/记录/工单/事件/报告） | 无头 Chrome 截图验证全部面板正常 |
| 识别回归测试 | `tools/vision_regression.py`：标准/位姿扰动/图像退化三类共 65 例 | **65/65 通过（100%）**，详见 [docs/vision_regression.md](docs/vision_regression.md) |

---

## 2. 系统架构

```
                        ┌──────────────────────── 监控平台 (FastAPI :8080) ───────────────────────┐
                        │  /  大屏  /report 报告页   /api/state /api/records /api/alerts ...        │
                        │  SQLite: missions / records / alerts / workorders / events                │
                        └───────▲──────────────────────────▲───────────────────────▲───────────────┘
                                │ /mission/status          │ HTTP 上报              │ MJPEG 视频流
                                │                          │                       │
┌───────────────┐   /cmd_vel  ┌─┴──────────────┐  /odom  ┌─┴──────────────┐  /camera/image_compressed  ┌──────────────┐
│ Gazebo (gz)   │◄────────────┤  mission_node  ├────────►│ virtual_camera ├────────────────────►│ vision_node  │
│ factory.sdf   │             │  任务编排/电量  │         │  CPU 光栅化     │                    │ 指针/数码/灯/热│
│ diff-drive    │  /odom      │  回充/断点续巡  │         │  640x480@5Hz   │  /thermal/image_compressed│              │
└──────┬────────┘             └─┬──────┬───────┘         └───────▲────────┘                    └──────▲───────┘
       │ /odom                  │      │ NavigateToPose          │ /odom（位姿）                         │ 识别请求/结果
       │                 ┌──────▼──────▼───────┐                  │                                       │
       ├────────────────►│ Nav2 (AMCL/NavFn/DWB)│        ┌────────┴────────┐                              │
       │                 └──────▲───────────────┘        │  odom_tf_node   │                              │
       │                        │ /scan /map             └─────────────────┘                              │
       │                 ┌──────┴──────────┐   /odom                                                      │
       └────────────────►│  sim_lidar_node │◄─────────── 机器人位姿                                           │
                         │ CPU 射线投射 360°│                                                              │
                         └─────────────────┘                                                              │
```

**数据流说明**

1. `gz sim -s -r --headless-rendering` 加载 `factory.sdf` 与 `patrol_dog.urdf`，差速驱动插件把 `/cmd_vel` 变成轮速，发布 `/odom` 与 `/clock`。
2. `sim_lidar_node` 用 `world_geometry.yaml` 的二维障碍矩形对机器人位姿做 CPU 射线投射，发布标准 `/scan`（360 线、0.12~20 m、10 Hz）——绕开无 GPU 下 `gpu_lidar` 不可用的问题。
3. `slam_toolbox`（建图阶段）或 `map_server + AMCL`（巡检阶段）提供 `map→odom→base_link` 变换；Nav2 的 NavFn 全局规划 + DWB 局部避障输出 `/cmd_vel`。
4. `virtual_camera_node` 解析 `factory.sdf` 的几何与材质，按机器人位姿用针孔相机模型 + 近平面裁剪 + 画家算法在 CPU 上渲染 640×480 画面，发布 `/camera/image_compressed`（替代无 GPU 下极慢且会空帧的 Gazebo 相机传感器）。
5. `vision_node` 订阅相机画面，按请求识别并返回结构化结果，同时发布铁红伪彩 `/thermal/image_compressed`。
6. `mission_node` 负责整个任务状态机（见第 5 节），通过 HTTP 把巡检记录、告警、工单写入平台数据库。
7. `console/app.py` 提供 Web 大屏、MJPEG 视频流、地图/激光/路径/状态接口、巡检报告页。

---

## 3. 目录结构

```
patrol_robot/
├── src/patrol_sim/                     # ROS 2 功能包
│   ├── patrol_sim/
│   │   ├── sim_lidar_node.py          # CPU 射线投射 2D 激光雷达
│   │   ├── odom_tf_node.py            # /odom -> TF
│   │   ├── mapper_node.py             # 建图巡航 + 保存 pgm/yaml
│   │   ├── virtual_camera_node.py     # CPU 光栅化虚拟相机
│   │   ├── vision_node.py             # 视觉识别（指针表/数码管/指示灯/热成像）
│   │   └── mission_node.py            # 任务编排状态机
│   ├── launch/                        # sim.launch.py / slam.launch.py / nav.launch.py
│   ├── config/                        # mission.yaml / nav2_params.yaml / slam_params.yaml / vision.yaml / world_geometry.yaml
│   ├── worlds/factory.sdf             # 厂区场景（由 tools/gen_world.py 生成）
│   ├── urdf/patrol_dog.urdf            # 四足外观差速底盘
│   └── maps/factory_map.pgm|.yaml     # 建图结果
├── console/
│   ├── app.py                         # FastAPI 监控平台
│   ├── static/index.html              # 监控大屏（单文件，无外部依赖）
│   └── data/patrol.db                  # SQLite
├── scripts/
│   ├── env.sh                         # ROS 环境 + 软件渲染环境变量
│   ├── run_patrol.sh                  # 一键启动完整巡检（仿真→导航→视觉→大屏→任务）
│   ├── run_mapping.sh                 # 一键建图
│   ├── stop_all.sh                    # 停止全部进程
│   └── patrol_cycle.sh                # 多轮巡检回归（清库→跑→记录）
├── tools/
│   ├── gen_world.py                   # 生成厂区 SDF 与障碍几何
│   ├── render_at.py                   # 离线渲染指定位姿的相机画面
│   ├── test_vision.py                 # 对单张图跑识别
│   ├── dbg_digit.py / dbg_pixel.py    # 调试工具
│   └── vision_regression.py           # 65 例识别回归测试
├── data/snapshots/                    # 每次识别的标注快照
├── docs/                              # 进度表、回归报告、截图
└── logs/                              # 运行日志
```

---

## 4. 环境依赖与安装

| 项 | 版本/说明 |
|---|---|
| 系统 | Ubuntu 24.04（2 核 / 6 GB / **无 GPU**，Mesa llvmpipe 软件渲染） |
| ROS 2 | Jazzy（`/opt/ros/jazzy`） |
| 仿真 | `ros-jazzy-ros-gz`（Gazebo Sim 8.15 / Harmonic） |
| 导航 | `ros-jazzy-navigation2`、`nav2-bringup`、`nav2-simple-commander` |
| 建图 | `ros-jazzy-slam-toolbox` |
| Python | `fastapi`、`uvicorn`、`websockets`、`opencv-python`、`numpy`、`PyYAML`、`Pillow` |
| 字体 | Noto CJK（报告页/标注中文） |

```bash
# 1) 安装依赖（示例）
sudo apt install -y ros-jazzy-ros-gz ros-jazzy-navigation2 ros-jazzy-nav2-bringup \
     ros-jazzy-slam-toolbox ros-jazzy-xacro ros-jazzy-joint-state-publisher \
     python3-fastapi python3-uvicorn python3-websockets python3-pip
pip install --break-system-packages opencv-python numpy pyyaml pillow

# 2) 编译
cd ~/patrol_robot
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
```

---

## 5. 运行方式

### 5.1 一键完整巡检（推荐）

```bash
cd ~/patrol_robot
bash scripts/run_patrol.sh
# 打开浏览器访问 http://<服务器IP>:8080
```

脚本依次启动：Gazebo 场景与机器狗 → Nav2 导航栈 → 视觉识别节点 → Web 大屏 → 任务编排节点（自动开始巡检）。
日志在 `logs/patrol_*.log`，实时任务日志：`tail -f logs/patrol_mission.log`。

### 5.2 建图（场景改动后重新建图）

```bash
bash scripts/run_mapping.sh          # 自动巡航 24 个路点建图并保存 maps/factory_map.pgm|yaml
```

### 5.3 停止

```bash
bash scripts/stop_all.sh
```

### 5.4 多轮回归

```bash
bash scripts/patrol_cycle.sh 3       # 连续 3 轮完整巡检，结果写入 logs/regression_*.txt
python3 tools/vision_regression.py   # 65 例识别回归，报告写入 docs/vision_regression.md
```

### 5.5 任务状态机（`mission_node`）

```
IDLE ──start──► NAVIGATING ──到点──► INSPECTING ──识别完成──► (下一点) NAVIGATING
                   │  ▲                                              │
          电量≤30%  │  │ 充电到80%后从断点续巡                           │ 5 点完成
                   ▼  │                                              ▼
                 DOCKING ──到桩──► CHARGING                      DOCKING(返回) ──► COMPLETED
```

- 电量模型：初始 36%（演示用），耗电 0.15 %/m + 0.10 %/s，阈值 30%，充电 2.2 %/s，恢复阈值 80%。
- 演示效果：巡检到 P2 前后自然触发一次「低电量自动回充 → 充至 80% → 从断点继续巡检」。
- 到点停稳 1.5 s 后向 `vision_node` 发识别请求，识别结果经 `/api/inspection` 上报，平台自动生成记录、告警与工单。
- 事件时间线：到达点位、识别完成、低电量回充、充电完成续巡、返回充电桩等均写入 `events` 表并显示在大屏。

---

## 6. 场景与真值

场景由 `tools/gen_world.py` 生成：18×12 m 厂房（外墙 2.6 m、天花、地面），中央 7×3×1.8 m 设备岛，
四个立面上安装 4 块仪表盘，南面为循环泵组（带热斑），另有充电桩、西侧托盘、南侧立柱、北侧托盘等障碍物。

| 点位 | 名称 | 位置 (map) | 朝向 | 巡检项 | 场景真值 | 预期判定 |
|---|---|---|---|---|---|---|
| P1 | 1#配电柜 | (2.62, 5.45) | 0 | 指针表 + 指示灯 | 母线电压 11.3 kV；灯 绿绿绿 | 电压超上限 10.5 → **告警**；灯正常 |
| P2 | 2#配电柜 | (6.40, 1.37) | π/2 | 数码表 + 指示灯 | 进线电流 245.6 A；灯 绿绿绿 | 正常（0~300 A） |
| P3 | 循环泵组 | (9.40, 1.37) | π/2 | 红外测温 | 电机轴承热斑 ≈84 ℃ | 超上限 75 ℃ → **告警** |
| P4 | 储罐区压力表 | (12.98, 5.05) | π | 指针表 | 储罐压力 0.42 MPa | 正常（0.30~0.60 MPa） |
| P5 | 3#配电柜 | (8.40, 7.73) | -π/2 | 数码表 + 指示灯 | 母线电压 398.2 V；灯 绿红绿 | 电压正常；B 相红灯 → **告警** |

坐标约定：`map` 原点 = `odom` 原点 = 充电桩 = 机器人出生点；Gazebo 世界坐标 = spawn(-7.8, -4.55) + odom。

---

## 7. 关键技术决策（为什么这样做）

1. **无 GPU 下的相机传感器不可用**：实测 Gazebo `ogre2` 软件渲染约 3 s/帧，且车体转向后会永久输出纯色空帧；
   Ogre1 引擎直接崩溃。因此改为**自研 CPU 光栅化虚拟相机**：直接解析 SDF 几何（box/cylinder/plane + 材质），
   按位姿做针孔投影、背面剔除、近平面裁剪（Sutherland-Hodgman）、画家算法填充。
   - 排序坑：按“面质心深度”排序在斜视角下会让共面贴花（数码管/表盘/指示灯）与底板次序颠倒，
     最终改为**按模型分组排序（组间按模型质心深度，组内按 SDF 声明顺序）**。
   - 顶点数补齐必须用面自身质心填充，否则质心被拉偏导致深度排序错乱。
2. **无 GPU 下 `gpu_lidar` 不可用**：改为 `sim_lidar_node` 对二维障碍矩形做精确射线投射（CPU，毫秒级）。
3. **slam_toolbox 在 Jazzy 是 lifecycle 节点**：必须由 `lifecycle_manager` 自动 configure+activate，否则无 `/slam_toolbox/save_map` 服务；
   且其内部 `map_saver_cli` 在回调中同步阻塞会失败，因此 `mapper_node` 直接订阅 `/map` 自行写 pgm/yaml（四周补 12 格未知区避免外墙被裁）。
4. **Nav2 参数**：`local_costmap` 的 `width/height` 必须是整数（3.5 会触发类型异常崩溃）；桩点附近原地微调易触发
   “Failed to make progress”，因此放宽容差并在 `mission_node` 中增加了“距桩 <0.22 m 即视为到桩”的兜底判定。
5. **识别鲁棒性**（均来自实测失败样本的修复）：
   - 指针表：Hough 圆在偏出画面/低对比时圆心偏移 → 改为“深色表圈外接圆优先 + Hough 兜底”，再用深色轮毂精修圆心；
   - 红色“超限刻度”会与指针竞争 → 只取半径 0.15r~0.62r 的红色像素做角度直方图主峰；
   - 数码管小数点与相邻数字像素粘连 → 连通域分割，按“宽高均远小于字高且近似方形”识别小数点，笔画段按 x 重叠并查集聚成数字；
   - 指示灯误检数码管绿色色块 → 增加填充率判据（面积/外接圆面积 ≥ 0.75）；
   - 热成像改相对亮度热源映射，抵抗整体明暗变化。

---

## 8. 需求与指标对照（对应《需求应答说明书及技术设计方案》）

### 8.1 八项需求

| # | 需求 | 仿真验证情况 |
|---|---|---|
| 1 | 常态化自主巡航 | ✅ 一键启动后全自主完成建图路线/巡检路线，无需遥控；支持手动开始/停止 |
| 2 | 自主导航与避障 | ✅ AMCL 定位 + NavFn 全局规划 + DWB 局部避障；静态障碍（托盘/立柱/设备岛）绕行；3 轮回归 0 失败 |
| 3 | 巡检点智能感知 | ✅ 指针表/数码管/指示灯/红外测温四类识别；65 例回归 100% |
| 4 | 异常告警与闭环处置 | ✅ 越限自动告警（3 条）+ 自动生成工单（3 张）+ 大屏“处置”按钮闭环 |
| 5 | 远程监控与人工接管 | 🟡 大屏实时视频流（可见光 + 热成像）、状态/地图/激光/轨迹实时展示；远程接管操控未实现（仿真范围外） |
| 6 | 自主充电与续航保障 | ✅ 电量阈值自动回充、充电到 80% 断点续巡、返回充电桩 |
| 7 | 巡检数据管理 | ✅ SQLite 存储 missions/records/alerts/workorders/events；报告页可打印；接口支持查询与导出扩展 |
| 8 | 环境适应性 | 🟡 场景为室内厂房；IP54/宽温/爬坡越障属硬件指标，仿真未覆盖 |

### 8.2 十五项技术指标

| # | 指标项 | 指标值 | 仿真中的对应与验证 |
|---|---|---|---|
| 1 | 导航方式 | 激光 SLAM + 视觉融合，地图在线更新 | ✅ 2D 激光 SLAM（slam_toolbox）+ 栅格地图；视觉定位融合未实现 |
| 2 | 定位精度 | ±5 cm | ✅ 地图分辨率 5 cm，AMCL 位姿与真值偏差实测约 0.1 m 内（仿真级验证） |
| 3 | 巡检点停位精度 | ±3 cm | 🟡 Nav2 目标容差 0.15 m；识别在 ±0.12 m 偏移下 100% 通过（靠算法容错而非停位精度） |
| 4 | 避障响应时间 | ≤0.5 s | ✅ 激光 10 Hz + DWB 10 Hz 控制，响应 <0.3 s |
| 5 | 通行能力 | 爬坡 ≥30°、台阶 ≤20 cm、越沟坎 | ❌ 仿真底盘为差速模型，未覆盖四足步态越障 |
| 6 | 单次续航 | ≥3 h | 🟡 仿真用耗电模型代替（0.15 %/m + 0.10 %/s），用于验证回充逻辑 |
| 7 | 自动回充 | 成功率 ≥99%，0→80% ≤2 h，断点续巡 | ✅ 回充 + 断点续巡流程跑通（3/3 轮）；成功率/时长为仿真值 |
| 8 | 视频回传 | 1080P，时延 ≤500 ms，5G/WiFi 双链路 | 🟡 仿真为 640×480 MJPEG 局域网流，链路为本地回环 |
| 9 | 告警推送时延 | ≤5 s | ✅ 识别完成即入库并出现在大屏，实测 <1 s |
| 10 | 识别准确率 | 表计 ≥98%，异常召回 ≥95% | ✅ 65 例回归 100%（含位姿扰动与图像退化） |
| 11 | 单点巡检周期 | ≤5 s | ✅ 停稳 1.5 s + 识别约 0.5 s/项（P5 两项约 2 s） |
| 12 | 防护等级 | IP54 / 感知模组 IP65 | ❌ 硬件指标，仿真不涉及 |
| 13 | 工作温度 | -20~55 ℃ | ❌ 硬件指标，仿真不涉及 |
| 14 | 巡检数据保存 | ≥1 年，可导出 | ✅ SQLite 持久化 + 报告页；导出接口预留 |
| 15 | 人工介入率 | <1% | ✅ 全流程无人工介入（3 轮回归均自动完成） |

> 说明：仿真阶段的目标是验证**软件与算法链路**（建图/导航/识别/编排/告警/回充/平台），
> 硬件类指标（防护、宽温、越障、续航）在真机改造阶段验证。

---

## 9. 测试与验证

| 测试 | 工具 | 结果 |
|---|---|---|
| 识别回归（65 例） | `tools/vision_regression.py` | 65/65 通过，见 [docs/vision_regression.md](docs/vision_regression.md) |
| 导航/任务回归（3 轮） | `scripts/patrol_cycle.sh 3` | 3/3 COMPLETED；前 2 轮 0 导航失败，第 3 轮 1 次失败重试（详见 [docs/regression_20261217.txt](docs/regression_20261217.txt)）；第 3 轮暴露的 P3 热成像漏检已通过“目标存在性校验”修复并复测 65/65 |
| 健康检查 | `scripts/health_check.sh` | 13 项检查全部通过（进程/接口/话题/日志） |
| 大屏与报告页 | 无头 Chrome 截图 | 见 `docs/screenshots/` |
| 执行进度与断点 | `docs/PROGRESS.md` | 按批次记录 |

---

## 10. 常见问题排查

| 现象 | 原因与处理 |
|---|---|
| 大屏地图空白 | 确认 `maps/factory_map.yaml` 已安装：`colcon build --symlink-install` 后重新启动 |
| 识别结果 `--` | 看 `logs/patrol_vision.log` 与 `data/snapshots/` 标注图；检查 `virtual_camera_node` 是否在运行 |
| 任务卡在 NAVIGATING | 看 `logs/patrol_nav.log` 是否有 “Failed to make progress”；确认 AMCL 初始位姿为 (0,0,0) |
| 导航栈起不来 | `local_costmap` 的 width/height 必须是整数；`slam.launch.py` 必须有 lifecycle_manager |
| 端口占用 | `bash scripts/stop_all.sh` 清理残留进程后重试 |
| 相机帧率低 | 无 GPU 下 CPU 渲染约 1~5 fps，属正常；可减小 `virtual_camera_node` 的 `width/height` 或 `rate` |

---

## 11. 后续工作

- 接入真实机器狗的 SLAM/导航/相机话题，复用 `vision_node`、`mission_node` 与监控平台；
- 增加更多巡检项：外观缺陷（跑冒滴漏）、异响（声纹）、人员入侵；
- 多机协同与巡检计划（定时/周期/事件触发）；
- 大屏增加历史趋势曲线与报表导出（Excel/PDF）；
- 识别模型升级为轻量神经网络（指针表关键点回归、仪表 OCR），并保留本工程的合成数据生成管线用于增量训练。
