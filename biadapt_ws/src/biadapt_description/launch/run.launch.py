import os
import re
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, LogInfo
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def _configured_runtime_topics() -> list[str]:
    """Read the bridge topics actually configured by the Gazebo launch."""
    bridge_file = (
        Path(get_package_share_directory('biadapt_description'))
        / 'launch' / 'gazebo.launch.py'
    )
    text = bridge_file.read_text(encoding='utf-8')
    return sorted(set(re.findall(r"'(/[^']+?)@[^']+'", text)))


def generate_launch_description():
    runtime_topics = ' '.join(_configured_runtime_topics())
    declare_debug_enable_cmd = DeclareLaunchArgument(
        'debug_enable',
        default_value='False',
    )
    declare_skill_internal_prefix_cmd = DeclareLaunchArgument(
        'skill_internal_prefix',
        default_value='/biadapt_internal',
    )
    declare_run_id_cmd = DeclareLaunchArgument(
        'run_id',
        default_value='',
    )
    declare_run_planner_cmd = DeclareLaunchArgument(
        'run_planner',
        default_value='True',
    )
    declare_run_watchdog_cmd = DeclareLaunchArgument(
        'run_watchdog',
        default_value='True',
    )

    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time',
        default_value='True',
    )
    pkg_biadapt_desc = get_package_share_directory('biadapt_description')
    xacro_path = os.path.join(pkg_biadapt_desc, 'urdf', 'BiAdaptRobot.xacro')
    params = {
        'robot_description': ParameterValue(
            Command(
                ['xacro ', xacro_path, ' debug_enable:=', LaunchConfiguration('debug_enable')]
            ),
            value_type=str,
        ),
        'use_sim_time': ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool),
    }

    node_robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        output='screen',
        parameters=[params],
    )

    launch_dir = os.path.join(pkg_biadapt_desc, 'launch')

    declare_run_rviz_cmd = DeclareLaunchArgument(
        'run_rviz',
        default_value='False',
    )
    run_rviz = LaunchConfiguration('run_rviz')
    run_rviz_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, 'rviz.launch.py')),
        condition=IfCondition(run_rviz),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
        }.items(),
    )

    declare_run_gazebo_cmd = DeclareLaunchArgument(
        'run_gazebo',
        default_value='True',
    )
    run_gazebo = LaunchConfiguration('run_gazebo')
    run_gazebo_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, 'gazebo.launch.py')),
        condition=IfCondition(run_gazebo),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
        }.items(),
    )

    declare_run_slam_cmd = DeclareLaunchArgument(
        'run_slam',
        default_value='False',
    )
    run_slam = LaunchConfiguration('run_slam')
    run_slam_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, 'slam.launch.py')),
        condition=IfCondition(run_slam),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
        }.items(),
    )

    declare_run_nav2_cmd = DeclareLaunchArgument(
        'run_nav2',
        default_value='False',
    )
    run_nav2 = LaunchConfiguration('run_nav2')
    run_nav2_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, 'nav2.launch.py')),
        condition=IfCondition(run_nav2),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
        }.items(),
    )

    declare_run_moveit_cmd = DeclareLaunchArgument(
        'run_moveit',
        default_value='True',
    )
    run_moveit = LaunchConfiguration('run_moveit')
    pkg_biadapt_moveit = get_package_share_directory('biadapt_moveit_config')
    moveit_launch_dir = os.path.join(pkg_biadapt_moveit, 'launch')
    run_moveit_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(moveit_launch_dir, 'moveit.launch.py')),
        condition=IfCondition(run_moveit),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
        }.items(),
    )

    declare_run_move_group_cmd = DeclareLaunchArgument(
        'run_move_group',
        default_value='True',
    )
    run_move_group = LaunchConfiguration('run_move_group')
    pkg_biadapt_move_group = get_package_share_directory('biadapt_move_group')
    move_group_launch_dir = os.path.join(pkg_biadapt_move_group, 'launch')
    run_move_group_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(move_group_launch_dir, 'move_group.launch.py')),
        condition=IfCondition(run_move_group),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
            'run_id': LaunchConfiguration('run_id'),
        }.items(),
    )

    declare_run_orchestrator_cmd = DeclareLaunchArgument(
        'run_orchestrator',
        default_value='True',
    )
    run_orchestrator = LaunchConfiguration('run_orchestrator')
    pkg_biadapt_orchestrator = get_package_share_directory('biadapt_orchestrator')
    orchestrator_launch_dir = os.path.join(pkg_biadapt_orchestrator, 'launch')
    run_orchestrator_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(orchestrator_launch_dir, 'orchestrator.launch.py')
        ),
        condition=IfCondition(run_orchestrator),
        launch_arguments={
            'use_sim_time': LaunchConfiguration('use_sim_time'),
            'debug_enable': LaunchConfiguration('debug_enable'),
            'skill_internal_prefix': LaunchConfiguration('skill_internal_prefix'),
            'run_planner': LaunchConfiguration('run_planner'),
            'run_watchdog': LaunchConfiguration('run_watchdog'),
            'run_id': LaunchConfiguration('run_id'),
        }.items(),
    )

    return LaunchDescription(
        [
            declare_debug_enable_cmd,
            declare_skill_internal_prefix_cmd,
            declare_run_id_cmd,
            declare_run_planner_cmd,
            declare_run_watchdog_cmd,
            declare_use_sim_time_cmd,
            LogInfo(msg=f'configured runtime bridge topics: {runtime_topics}'),
            node_robot_state_publisher,
            declare_run_rviz_cmd,
            run_rviz_cmd,
            declare_run_gazebo_cmd,
            run_gazebo_cmd,
            declare_run_slam_cmd,
            run_slam_cmd,
            declare_run_nav2_cmd,
            run_nav2_cmd,
            declare_run_moveit_cmd,
            run_moveit_cmd,
            declare_run_move_group_cmd,
            run_move_group_cmd,
            declare_run_orchestrator_cmd,
            run_orchestrator_cmd,
        ]
    )
