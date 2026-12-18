#!/bin/bash
# 全流程自主巡检：仿真环境 + Nav2 导航(AMCL) + 视觉识别 + 任务编排(自动开始) + Web 监控大屏
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
"$DIR/stop_all.sh" > /dev/null 2>&1
LOG_DIR="$PATROL_HOME/logs"
mkdir -p "$LOG_DIR"

echo "[run_patrol] 1/5 启动 Gazebo 工厂场景与机器狗…"
nohup ros2 launch patrol_sim sim.launch.py > "$LOG_DIR/patrol_sim.log" 2>&1 < /dev/null &
sleep 20

echo "[run_patrol] 2/5 启动 Nav2 导航栈（map_server + AMCL + 规划控制）…"
nohup ros2 launch patrol_sim nav.launch.py > "$LOG_DIR/patrol_nav.log" 2>&1 < /dev/null &

echo "[run_patrol] 3/5 启动视觉识别节点…"
nohup ros2 run patrol_sim vision_node > "$LOG_DIR/patrol_vision.log" 2>&1 < /dev/null &

echo "[run_patrol] 4/5 启动 Web 监控大屏…"
nohup python3 "$PATROL_HOME/console/app.py" > "$LOG_DIR/patrol_console.log" 2>&1 < /dev/null &

sleep 15
echo "[run_patrol] 5/5 启动任务编排节点（自动开始巡检）…"
nohup ros2 run patrol_sim mission_node --ros-args -p autostart:=true > "$LOG_DIR/patrol_mission.log" 2>&1 < /dev/null &
sleep 2

IP=$(hostname -I | awk '{print $1}')
echo "[run_patrol] 已启动。监控大屏: http://${IP}:8080  日志目录: ${LOG_DIR}"
echo "[run_patrol] 实时查看任务日志: tail -f ${LOG_DIR}/patrol_mission.log"
