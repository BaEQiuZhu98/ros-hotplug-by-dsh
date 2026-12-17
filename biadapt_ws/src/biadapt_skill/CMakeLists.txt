cmake_minimum_required(VERSION 3.8)
project(biadapt_skill)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclpy REQUIRED)
find_package(rclcpp_action REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  find_package(ament_lint_auto REQUIRED)
  # the following line skips the linter which checks for copyrights
  # comment the line when a copyright and license is added to all source files
  set(ament_cmake_copyright_FOUND TRUE)
  # the following line skips cpplint (only works in a git repo)
  # comment the line when this package is in a git repo and when
  # a copyright and license is added to all source files
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
  ament_add_pytest_test(test_action_metadata test/test_action_metadata.py)
endif()

install(DIRECTORY
  config
  DESTINATION share/${PROJECT_NAME}/
)

set(action_files
  "action/DualArmPick.action"
  "action/DualArmRelease.action"
  "action/DualArmReset.action"
  "action/DualArmVertical.action"
  "action/ExecuteSkillSeq.action"
  "action/NavigateToPose.action"
  "action/PlanAndExecute.action"
  "action/SingleArmPick.action"
  "action/Wait.action"
)

set(srv_files
  "srv/ConfigSkill.srv"
)

set(msg_files
  "msg/SkillContract.msg"
  "msg/SkillResult.msg"
  "msg/SkillSet.msg"
  "msg/SkillStep.msg"
  "msg/WorldState.msg"
  "msg/ExecutionHeartbeat.msg"
  "msg/WatchdogStatus.msg"
  "msg/SafetyStopRequest.msg"
)

rosidl_generate_interfaces(${PROJECT_NAME}
  ${action_files}
  ${srv_files}
  ${msg_files}
  DEPENDENCIES action_msgs builtin_interfaces std_msgs
)

ament_package()
