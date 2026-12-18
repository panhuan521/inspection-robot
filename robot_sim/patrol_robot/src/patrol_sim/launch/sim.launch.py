"""启动 Gazebo 工厂场景 + 巡检机器狗 + 传感器桥接。

用法:
  ros2 launch patrol_sim sim.launch.py
  ros2 launch patrol_sim sim.launch.py world:=/path/to/factory.sdf
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory("patrol_sim")
    default_world = os.path.join(pkg, "worlds", "factory.sdf")
    urdf_path = os.path.join(pkg, "urdf", "patrol_dog.urdf")

    with open(urdf_path, "r", encoding="utf-8") as fh:
        robot_description = fh.read()

    world_arg = DeclareLaunchArgument("world", default_value=default_world)
    x_arg = DeclareLaunchArgument("x", default_value="-7.8")
    y_arg = DeclareLaunchArgument("y", default_value="-4.55")
    z_arg = DeclareLaunchArgument("z", default_value="0.40")
    yaw_arg = DeclareLaunchArgument("yaw", default_value="0.0")

    world = LaunchConfiguration("world")

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description, "use_sim_time": True}],
    )

    gz_sim = ExecuteProcess(
        cmd=["gz", "sim", "-s", "-r", "--headless-rendering", "-v", "4", world],
        output="screen",
    )

    spawn = Node(
        package="ros_gz_sim",
        executable="create",
        output="screen",
        arguments=[
            "-name", "patrol_dog",
            "-topic", "robot_description",
            "-x", LaunchConfiguration("x"),
            "-y", LaunchConfiguration("y"),
            "-z", LaunchConfiguration("z"),
            "-Y", LaunchConfiguration("yaw"),
        ],
    )

    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        output="screen",
        arguments=[
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist",
            "/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry",
        ],
    )

    odom_tf = Node(
        package="patrol_sim",
        executable="odom_tf_node",
        output="screen",
        parameters=[{"use_sim_time": True}],
    )

    sim_lidar = Node(
        package="patrol_sim",
        executable="sim_lidar_node",
        output="screen",
        parameters=[{"use_sim_time": True}],
    )

    virtual_camera = Node(
        package="patrol_sim",
        executable="virtual_camera_node",
        output="screen",
        parameters=[{"use_sim_time": True}],
    )

    return LaunchDescription([
        world_arg, x_arg, y_arg, z_arg, yaw_arg,
        robot_state_publisher,
        gz_sim,
        TimerAction(period=9.0, actions=[spawn]),
        TimerAction(period=8.0, actions=[bridge]),
        TimerAction(period=10.0, actions=[odom_tf, sim_lidar, virtual_camera]),
    ])
