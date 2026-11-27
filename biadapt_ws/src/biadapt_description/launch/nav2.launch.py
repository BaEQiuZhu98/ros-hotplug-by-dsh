

import os

from ament_index_python.packages import get_package_share_directory

from launch.actions import DeclareLaunchArgument
from launch import LaunchDescription
from launch_ros.actions import Node
from launch.substitutions import LaunchConfiguration
from launch.actions import GroupAction
from launch_ros.actions import SetParameter

from nav2_common.launch import RewrittenYaml

def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time', default_value='True',
    )

    pkg_biadapt_desc = get_package_share_directory('biadapt_description')
    declare_map_yaml_file_cmd = DeclareLaunchArgument(
        'map_yaml_file',
        default_value=os.path.join(pkg_biadapt_desc, 'maps', 'simple.yaml')
    )
    nav2_map_server_node = Node(
        package='nav2_map_server',
        executable='map_server',
        output='screen',
        parameters=[
            {
                'yaml_filename': LaunchConfiguration('map_yaml_file'),
            }
        ],
    )

    declare_nav2_yaml_file_cmd = DeclareLaunchArgument(
        'nav2_yaml_file',
        default_value=os.path.join(pkg_biadapt_desc, 'config', 'nav2.yaml')
    )
    param_substitutions = {'use_sim_time': LaunchConfiguration('use_sim_time')}
    configured_params = RewrittenYaml(
        source_file=LaunchConfiguration('nav2_yaml_file'),
        param_rewrites=param_substitutions,
        convert_types=True,
    )

    amcl_node = Node(
        package='nav2_amcl',
        executable='amcl',
        output='screen',
        parameters=[configured_params],
    )

    planner_server_node = Node(
        package='nav2_planner',
        executable='planner_server',
        output='screen',
        parameters=[configured_params],
    )

    controller_server_node = Node(
        package='nav2_controller',
        executable='controller_server',
        output='screen',
        parameters=[configured_params],
        remappings=[("cmd_vel", "/diff_drive_controller/cmd_vel")]
    )

    bt_navigator_node = Node(
        package='nav2_bt_navigator',
        executable='bt_navigator',
        output='screen',
        parameters=[configured_params],
    )

    behavior_server_node = Node(
        package='nav2_behaviors',
        executable='behavior_server',
        output='screen',
        parameters=[configured_params],
    )

    lifecycle_nodes = ['map_server', 'amcl', 'planner_server', 'controller_server', 'bt_navigator', 'behavior_server']    
    lifecycle_manager = Node(
        package='nav2_lifecycle_manager',
        executable='lifecycle_manager',
        name='lifecycle_manager_navigation',
        output='screen',
        parameters=[
            {'autostart': True},
            {'node_names': lifecycle_nodes}
        ],
    )

    nav2_load_nodes = GroupAction(
        actions=[
            SetParameter('use_sim_time', LaunchConfiguration('use_sim_time')),
            nav2_map_server_node,
            amcl_node,
            planner_server_node,
            controller_server_node,
            bt_navigator_node,
            behavior_server_node,
            lifecycle_manager,
        ],
    )

    return LaunchDescription([
        declare_use_sim_time_cmd,
        declare_map_yaml_file_cmd,
        declare_nav2_yaml_file_cmd,
        nav2_load_nodes
    ])
