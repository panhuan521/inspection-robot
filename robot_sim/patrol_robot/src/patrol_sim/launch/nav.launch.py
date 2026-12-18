"""启动 Nav2 自主导航栈（AMCL 定位 + 全局/局部规划 + 行为树 + DWB 控制）。"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory("patrol_sim")
    default_params = os.path.join(pkg, "config", "nav2_params.yaml")
    default_map = os.path.join(pkg, "maps", "factory_map.yaml")

    params_arg = DeclareLaunchArgument("params_file", default_value=default_params)
    map_arg = DeclareLaunchArgument("map", default_value=default_map)
    params_file = LaunchConfiguration("params_file")
    map_yaml = LaunchConfiguration("map")

    common = [params_file, {"use_sim_time": True}]

    map_server = Node(
        package="nav2_map_server", executable="map_server", name="map_server", output="screen",
        parameters=[params_file, {"use_sim_time": True, "yaml_filename": map_yaml}],
    )
    amcl = Node(
        package="nav2_amcl", executable="amcl", name="amcl", output="screen",
        parameters=common,
    )
    planner = Node(
        package="nav2_planner", executable="planner_server", name="planner_server", output="screen",
        parameters=common,
    )
    controller = Node(
        package="nav2_controller", executable="controller_server", name="controller_server", output="screen",
        parameters=common,
    )
    behavior = Node(
        package="nav2_behaviors", executable="behavior_server", name="behavior_server", output="screen",
        parameters=common,
    )
    bt = Node(
        package="nav2_bt_navigator", executable="bt_navigator", name="bt_navigator", output="screen",
        parameters=common,
    )
    lifecycle = Node(
        package="nav2_lifecycle_manager", executable="lifecycle_manager", name="lifecycle_manager_navigation",
        output="screen",
        parameters=[{
            "use_sim_time": True,
            "autostart": True,
            "bond_timeout": 4.0,
            "node_names": [
                "map_server", "amcl", "planner_server", "controller_server",
                "behavior_server", "bt_navigator",
            ],
        }],
    )
    return LaunchDescription([
        params_arg, map_arg, map_server, amcl, planner, controller, behavior, bt, lifecycle,
    ])
