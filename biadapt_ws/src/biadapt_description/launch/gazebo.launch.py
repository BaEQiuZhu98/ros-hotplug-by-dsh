import os
import xacro

from ament_index_python.packages import get_package_share_directory

from launch.actions import DeclareLaunchArgument
from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration

def generate_launch_description():
    declare_use_sim_time_cmd = DeclareLaunchArgument(
        'use_sim_time', default_value='True',
    )

    pkg_biadapt_desc = get_package_share_directory('biadapt_description')
    xacro_path = os.path.join(pkg_biadapt_desc, 'config', 'biadapt_world.xacro.sdf')
    robot_description = xacro.process_file(xacro_path).toxml()
    world_sdf = '/tmp/biadapt_world.sdf'
    with open(f"{world_sdf}", 'w', encoding='utf-8') as f:
        f.write(robot_description)

    pkg_ros_gz_sim = get_package_share_directory('ros_gz_sim')
    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_ros_gz_sim, 'launch', 'gz_sim.launch.py')),
        launch_arguments={
            'gz_args': f"-r {world_sdf}"
        }.items(),
    )

    spawn = Node(
        package='ros_gz_sim',
        executable='create',
        parameters=[{'name': 'biadapt', 'topic': '/robot_description'}],
        output='screen',
    )

    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}],
        arguments=[
            '/world/biadapt/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/scan@sensor_msgs/msg/LaserScan@gz.msgs.LaserScan',
            '/rgbd_camera/image@sensor_msgs/msg/Image@gz.msgs.Image',
            '/rgbd_camera/depth_image@sensor_msgs/msg/Image@gz.msgs.Image',
            '/rgbd_camera/points@sensor_msgs/msg/PointCloud2@gz.msgs.PointCloudPacked',
            '/rgbd_camera/camera_info@sensor_msgs/msg/CameraInfo@gz.msgs.CameraInfo',
        ],
        remappings = [
            ('/world/biadapt/clock', '/clock'),
        ],
        output='screen',
    )

    controller_manager = Node(
        package="controller_manager",
        executable="spawner",
        name="controller_spawner",
        arguments=[
            "joint_state_broadcaster",
            "diff_drive_controller",
            "left_arm_controller",
            "right_arm_controller",
            "left_gripper_finger_l_controller",
            "left_gripper_finger_r_controller",
            "right_gripper_finger_l_controller",
            "right_gripper_finger_r_controller",
            "--param-file",
            os.path.join(pkg_biadapt_desc, 'config', 'biadapt_controller.yaml')
        ],
    )

    return LaunchDescription([
        declare_use_sim_time_cmd,
        gz_sim,
        spawn,
        bridge,
        controller_manager,
    ])
