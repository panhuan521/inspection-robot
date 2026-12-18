#!/bin/bash
# 停止所有巡检机器人仿真相关进程
pkill -9 -f "gz sim" 2>/dev/null
pkill -9 -f ros_gz_bridge 2>/dev/null
pkill -9 -f "patrol_sim/lib/patrol_sim" 2>/dev/null
pkill -9 -f robot_state_publisher 2>/dev/null
pkill -9 -f "ros2 launch patrol_sim" 2>/dev/null
pkill -9 -f "console/app.py" 2>/dev/null
pkill -9 -f "slam_toolbox" 2>/dev/null
pkill -9 -f "nav2_" 2>/dev/null
sleep 1
echo "[stop_all] done"
