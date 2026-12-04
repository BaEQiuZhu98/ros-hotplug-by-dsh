cmake_minimum_required(VERSION 3.8)
project(biadapt_move_group)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(std_msgs REQUIRED)
find_package(moveit_ros_planning_interface REQUIRED)
find_package(Threads REQUIRED)
find_package(control_msgs REQUIRED)

include_directories(include)

add_executable(biadapt_move_group
  src/biadpt_move_group.cpp
  src/biadpt_move_two_arm_task.cpp
)

target_compile_features(biadapt_move_group PUBLIC cxx_std_17)

ament_target_dependencies(biadapt_move_group
  rclcpp
  std_msgs
  control_msgs
)

target_link_libraries(biadapt_move_group
  moveit_ros_planning_interface::moveit_move_group_interface
  Threads::Threads
)

install(DIRECTORY
  launch
  DESTINATION share/${PROJECT_NAME}/
)

install(TARGETS biadapt_move_group
  DESTINATION lib/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  set(ament_cmake_copyright_FOUND TRUE)
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()