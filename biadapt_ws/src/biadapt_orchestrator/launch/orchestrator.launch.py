from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time', default_value='True',
    )
    declare_skill_internal_prefix_cmd = DeclareLaunchArgument(
        'skill_internal_prefix', default_value='',
    )
    declare_run_id_cmd = DeclareLaunchArgument(
        'run_id', default_value='',
    )
    declare_run_watchdog_cmd = DeclareLaunchArgument(
        'run_watchdog', default_value='True',
    )

    executor_node = Node(
        package='biadapt_orchestrator',
        executable='executor',
        output='screen',
        parameters=[
            {'use_sim_time': LaunchConfiguration('use_sim_time')},
            {'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix')},
            {'run_id': LaunchConfiguration('run_id')},
        ],
    )

    registry_node = Node(
        package='biadapt_orchestrator',
        executable='registry',
        output='screen',
        parameters=[
            {'use_sim_time': LaunchConfiguration('use_sim_time')},
            {'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix')},
        ],
    )

    declare_run_planner_cmd = DeclareLaunchArgument(
        'run_planner', default_value='True',
    )
    planner_node = Node(
        condition=IfCondition(LaunchConfiguration('run_planner')),
        package='biadapt_orchestrator',
        executable='planner',
        output='screen',
        parameters=[
            {'use_sim_time': LaunchConfiguration('use_sim_time')},
            {'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix')},
            {'run_id': LaunchConfiguration('run_id')},
        ],
    )

    watchdog_node = Node(
        condition=IfCondition(LaunchConfiguration('run_watchdog')),
        package='biadapt_orchestrator',
        executable='watchdog',
        output='screen',
        parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}],
    )

    return LaunchDescription([
        declare_use_sim_time_cmd,
        declare_skill_internal_prefix_cmd,
        declare_run_id_cmd,
        declare_run_planner_cmd,
        declare_run_watchdog_cmd,
        executor_node,
        registry_node,
        planner_node,
        watchdog_node,
    ])
