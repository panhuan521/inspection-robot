#!/bin/bash
# 公共环境：ROS 2 Jazzy + 项目安装空间 + 无 GPU 软件渲染
source /opt/ros/jazzy/setup.bash
export PATROL_HOME="$HOME/patrol_robot"
source "$PATROL_HOME/install/setup.bash"
export LIBGL_ALWAYS_SOFTWARE=1
export GALLIUM_DRIVER=llvmpipe
