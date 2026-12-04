import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch_ros.actions import Node
from launch.substitutions import LaunchConfiguration
from ament_index_python.packages import get_package_share_directory

from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time', default_value='True',
    )
    use_sim_time = LaunchConfiguration("use_sim_time")

    moveit_config = (
        MoveItConfigsBuilder(robot_name="biadapt", package_name="biadapt_moveit_config")
        .robot_description_semantic(Path("srdf") / "biadpt.srdf.xacro")
        .planning_pipelines(default_planning_pipeline="ompl", pipelines=["ompl", "pilz_industrial_motion_planner", "stomp", "chomp"])
        .to_moveit_configs()
    )

    move_group_node = Node(
        package="moveit_ros_move_group",
        executable="move_group",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            {
                "use_sim_time": use_sim_time,
                "publish_robot_description_semantic": True,
                "capabilities": "move_group/ExecuteTaskSolutionCapability",
            },
        ],
    )

    pkg_biadapt_desc = get_package_share_directory('biadapt_moveit_config')
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2_moveit",
        output="log",
        arguments=["-d", os.path.join(pkg_biadapt_desc, 'config', 'moveit.rviz')],
        parameters=[
            moveit_config.robot_description_kinematics,
            {
                "use_sim_time": use_sim_time,
            },
        ],
    )

    return LaunchDescription([
        declare_use_sim_time_cmd,
        move_group_node,
        rviz_node
    ])