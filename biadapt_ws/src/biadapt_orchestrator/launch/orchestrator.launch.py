import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch_ros.actions import Node
from launch.substitutions import LaunchConfiguration
from ament_index_python.packages import get_package_share_directory

from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    executor_node = Node(
        package="biadapt_orchestrator",
        executable="executor",
        output="screen",
    )

    registry_node = Node(
        package="biadapt_orchestrator",
        executable="registry",
        output="screen",
    )

    planner_node = Node(
        package="biadapt_orchestrator",
        executable="planner",
        output="screen",
    )

    return LaunchDescription([
        executor_node,
        registry_node,
        planner_node,
    ])