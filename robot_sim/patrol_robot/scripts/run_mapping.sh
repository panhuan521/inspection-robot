#!/bin/bash
# 建图阶段：启动仿真 + slam_toolbox，自动巡航一周后保存地图到 src/patrol_sim/maps/factory_map
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
"$DIR/stop_all.sh" > /dev/null
LOG_DIR="$PATROL_HOME/logs"
mkdir -p "$LOG_DIR" "$PATROL_HOME/src/patrol_sim/maps"
MAP_NAME="$PATROL_HOME/src/patrol_sim/maps/factory_map"

nohup ros2 launch patrol_sim sim.launch.py > "$LOG_DIR/mapping_sim.log" 2>&1 &
sleep 20
nohup ros2 launch patrol_sim slam.launch.py > "$LOG_DIR/mapping_slam.log" 2>&1 &
sleep 6
ros2 run patrol_sim mapper_node --ros-args -p save_name:="$MAP_NAME" 2>&1 | tee "$LOG_DIR/mapping_mapper.log"
sleep 3
"$DIR/stop_all.sh" > /dev/null
ls -la "$PATROL_HOME/src/patrol_sim/maps/"
echo "[run_mapping] finished"
