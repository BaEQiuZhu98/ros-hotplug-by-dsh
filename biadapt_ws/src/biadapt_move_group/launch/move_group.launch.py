import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch.actions import DeclareLaunchArgument
from launch import LaunchDescription
from launch_ros.actions import Node
from launch.substitutions import LaunchConfiguration
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time', default_value='True',
    )

    moveit_config = (
        MoveItConfigsBuilder(robot_name="biadapt", package_name="biadapt_moveit_config")
        .robot_description_semantic(Path("srdf") / "biadapt.srdf.xacro")
        .planning_pipelines(default_planning_pipeline="ompl", pipelines=["ompl", "pilz_industrial_motion_planner", "stomp", "chomp"])
        .to_moveit_configs()
    )

    biadapt_move_group_node = Node(
        package="biadapt_move_group",
        executable="biadapt_move_group",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            {'use_sim_time': LaunchConfiguration('use_sim_time')},
        ],
    )

    return LaunchDescription([
        declare_use_sim_time_cmd,
        biadapt_move_group_node,
    ])
