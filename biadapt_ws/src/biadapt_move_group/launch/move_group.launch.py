from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time',
        default_value='True',
    )
    declare_skill_internal_prefix_cmd = DeclareLaunchArgument(
        'skill_internal_prefix',
        default_value='',
    )

    moveit_config = (
        MoveItConfigsBuilder(robot_name='biadapt', package_name='biadapt_moveit_config')
        .robot_description_semantic(Path('srdf') / 'biadapt.srdf.xacro')
        .planning_pipelines(
            default_planning_pipeline='ompl',
            pipelines=['ompl', 'pilz_industrial_motion_planner', 'stomp', 'chomp'],
        )
        .to_moveit_configs()
    )

    biadapt_move_group_node = Node(
        package='biadapt_move_group',
        executable='biadapt_move_group',
        output='screen',
        parameters=[
            moveit_config.to_dict(),
            {'use_sim_time': LaunchConfiguration('use_sim_time')},
            {'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix')},
        ],
    )

    return LaunchDescription(
        [
            declare_skill_internal_prefix_cmd,
            declare_use_sim_time_cmd,
            biadapt_move_group_node,
        ]
    )
