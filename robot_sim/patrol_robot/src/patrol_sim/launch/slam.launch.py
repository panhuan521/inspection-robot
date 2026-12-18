"""启动 slam_toolbox 在线建图节点（Jazzy 版为 lifecycle 节点，需 lifecycle_manager 自动 configure+activate）。"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory("patrol_sim")
    params = os.path.join(pkg, "config", "slam_params.yaml")
    slam = Node(
        package="slam_toolbox",
        executable="async_slam_toolbox_node",
        name="slam_toolbox",
        output="screen",
        parameters=[params, {"use_sim_time": True}],
    )
    lifecycle_manager = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="lifecycle_manager_slam",
        output="screen",
        parameters=[
            {
                "use_sim_time": True,
                "autostart": True,
                "bond_timeout": 0.0,
                "attempt_respawn_reconnection": False,
                "node_names": ["slam_toolbox"],
            }
        ],
    )
    return LaunchDescription([slam, lifecycle_manager])
