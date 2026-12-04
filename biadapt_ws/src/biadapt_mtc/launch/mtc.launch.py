import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    moveit_config = (
        MoveItConfigsBuilder(robot_name="biadapt", package_name="biadapt_moveit_config")
        .robot_description_semantic(Path("srdf") / "biadpt.srdf.xacro")
        .planning_pipelines(default_planning_pipeline="ompl", pipelines=["ompl", "pilz_industrial_motion_planner", "stomp", "chomp"])
        .to_moveit_configs()
    )

    package = "biadapt_mtc"
    package_shared_path = get_package_share_directory(package)
    biadapt_mtc_node = Node(
        package=package,
        executable="biadapt_move_cube",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            os.path.join(package_shared_path, "config", "biadapt_move_cube_config.yaml"),
        ],
    )

    return LaunchDescription([
        biadapt_mtc_node,
    ])
