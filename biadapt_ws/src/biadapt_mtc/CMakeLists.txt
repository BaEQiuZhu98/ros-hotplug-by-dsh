cmake_minimum_required(VERSION 3.8)
project(biadapt_mtc)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
find_package(moveit_task_constructor_core REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclpy REQUIRED)

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # the following line skips the linter which checks for copyrights
  # comment the line when a copyright and license is added to all source files
  set(ament_cmake_copyright_FOUND TRUE)
  # the following line skips cpplint (only works in a git repo)
  # comment the line when this package is in a git repo and when
  # a copyright and license is added to all source files
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()

add_library(${PROJECT_NAME}_biadapt_move_cube_task SHARED src/biadapt_move_cube_task.cpp)
target_link_libraries(${PROJECT_NAME}_biadapt_move_cube_task ${moveit_task_constructor_core_TARGETS})
install(TARGETS ${PROJECT_NAME}_biadapt_move_cube_task
	ARCHIVE DESTINATION lib
	LIBRARY DESTINATION lib
	RUNTIME DESTINATION lib/${PROJECT_NAME})

set(parameter_filename ${name}_parameters)

include_directories(include)

function(gen_param_lib name)
  add_executable(${PROJECT_NAME}_${name} src/${name}.cpp)
  set(parameter_filename ${name}_parameters)
  generate_parameter_library(${parameter_filename} src/${parameter_filename}.yaml)
  target_link_libraries(${PROJECT_NAME}_${name} ${parameter_filename})
  target_link_libraries(${PROJECT_NAME}_${name} ${moveit_task_constructor_core_TARGETS})
  set_target_properties(${PROJECT_NAME}_${name} PROPERTIES OUTPUT_NAME ${name} PREFIX "")
  install(TARGETS ${PROJECT_NAME}_${name}
    ARCHIVE DESTINATION lib
    LIBRARY DESTINATION lib
    RUNTIME DESTINATION lib/${PROJECT_NAME}
  )
endfunction()

gen_param_lib(biadapt_move_cube)
target_link_libraries(${PROJECT_NAME}_biadapt_move_cube_task biadapt_move_cube_parameters)
target_link_libraries(${PROJECT_NAME}_biadapt_move_cube ${PROJECT_NAME}_biadapt_move_cube_task)

install(DIRECTORY
  config
  launch
  DESTINATION share/${PROJECT_NAME}/
)

ament_package()
