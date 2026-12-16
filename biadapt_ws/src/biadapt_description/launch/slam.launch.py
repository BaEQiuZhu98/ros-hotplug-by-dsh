import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import LifecycleNode


def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time',
        default_value='True',
    )

    pkg_biadapt_desc = get_package_share_directory('biadapt_description')
    declare_slam_params_file_cmd = DeclareLaunchArgument(
        'slam_params_file',
        default_value=os.path.join(pkg_biadapt_desc, 'config', 'slam_toolbox.yaml'),
    )

    start_async_slam_toolbox_node = LifecycleNode(
        package='slam_toolbox',
        executable='async_slam_toolbox_node',
        parameters=[
            {
                'use_sim_time': LaunchConfiguration('use_sim_time'),
                'slam_params_file': LaunchConfiguration('slam_params_file'),
            }
        ],
        output='screen',
        name='slam_toolbox',
        namespace='',
        autostart=True,
    )

    return LaunchDescription(
        [
            declare_use_sim_time_cmd,
            declare_slam_params_file_cmd,
            start_async_slam_toolbox_node,
        ]
    )
