#include <rclcpp_action/rclcpp_action.hpp>
#include <control_msgs/control_msgs/action/follow_joint_trajectory.hpp>

#include <biadapt_move_group/biadpt_move_two_arm_task.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_move_group");

namespace biadapt_move_group
{

TwoArmTask::TwoArmTask(rclcpp::Node::SharedPtr node)
    : left_arm_(node, "left_arm_group"), right_arm_(node, "right_arm_group")
{
    left_arm_.setMaxVelocityScalingFactor(0.2);
    left_arm_.setMaxAccelerationScalingFactor(0.2);
    right_arm_.setMaxVelocityScalingFactor(0.2);
    right_arm_.setMaxAccelerationScalingFactor(0.2);

    std::vector<std::string> finger_list{
        "left_gripper_finger_l_controller", "left_gripper_finger_r_controller",
        "right_gripper_finger_l_controller", "right_gripper_finger_r_controller"
    };
    for (const auto& c : finger_list) {
        pubs_.push_back(node->create_publisher<std_msgs::msg::Float64MultiArray>("/" + c + "/commands", 10));
    }
    node_ = node;
}

void TwoArmTask::run()
{
    // 初始位置
    left_arm_.setNamedTarget("left_init_state");
    left_arm_.move();
    right_arm_.setNamedTarget("right_init_state");
    right_arm_.move();

    // 移动到接近位
    left_arm_.setNamedTarget("left_no_touch_state");
    left_arm_.move();
    right_arm_.setNamedTarget("right_no_touch_state");
    right_arm_.move();

    // 夹爪张开
    publishOpenGripper();
    std::this_thread::sleep_for(std::chrono::milliseconds(500));

    // 移动到夹取位
    left_arm_.setNamedTarget("left_touch_state");
    left_arm_.move();
    right_arm_.setNamedTarget("right_touch_state");
    right_arm_.move();

    // 夹爪夹住
    publishCloseGripper();
    std::this_thread::sleep_for(std::chrono::milliseconds(500));
    
    // 上移
    liftDualArm("touch_up_state");
    std::this_thread::sleep_for(std::chrono::seconds(2));

    // 下移
    liftDualArm("touch_state");

    // 夹爪松开
    publishOpenGripper();
    std::this_thread::sleep_for(std::chrono::milliseconds(500));

    // 回到接近位
    left_arm_.setNamedTarget("left_no_touch_state");
    left_arm_.move();
    right_arm_.setNamedTarget("right_no_touch_state");
    right_arm_.move();

    // 回到初始位
    left_arm_.setNamedTarget("left_init_state");
    left_arm_.move();
    right_arm_.setNamedTarget("right_init_state");
    right_arm_.move();
}

void TwoArmTask::publishOpenGripper()
{
    std_msgs::msg::Float64MultiArray msg;
    msg.data = {-0.2};
    for (auto& p : pubs_) p->publish(msg);
}

void TwoArmTask::publishCloseGripper()
{
    std_msgs::msg::Float64MultiArray msg;
    msg.data = {0.2};
    for (auto& p : pubs_) p->publish(msg);
}

void TwoArmTask::liftDualArm(const std::string& state)
{
    moveit::planning_interface::MoveGroupInterface::Plan left_plan, right_plan;
    left_arm_.setNamedTarget("left_" + state);
    if (left_arm_.plan(left_plan) != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "left plan failed"); return;
    }
    right_arm_.setNamedTarget("right_" + state);
    if (right_arm_.plan(right_plan) != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "right plan failed"); return;
    }

    auto left_client = rclcpp_action::create_client<control_msgs::action::FollowJointTrajectory>(
        node_, "/left_arm_controller/follow_joint_trajectory");
    auto right_client = rclcpp_action::create_client<control_msgs::action::FollowJointTrajectory>(
        node_, "/right_arm_controller/follow_joint_trajectory");

    control_msgs::action::FollowJointTrajectory::Goal left_goal;
    left_goal.trajectory = left_plan.trajectory.joint_trajectory;
    control_msgs::action::FollowJointTrajectory::Goal right_goal;
    right_goal.trajectory = right_plan.trajectory.joint_trajectory;

    auto left_future = left_client->async_send_goal(left_goal);
    auto right_future = right_client->async_send_goal(right_goal);

    auto left_handle = left_future.get();
    auto right_handle = right_future.get();
    if (!left_handle || !right_handle) {
        RCLCPP_ERROR(LOGGER, "goal rejected"); return;
    }

    auto left_result = left_client->async_get_result(left_handle);
    auto right_result = right_client->async_get_result(right_handle);
    left_result.wait();
    right_result.wait();

    RCLCPP_INFO(LOGGER, "dual arm lift done");
}

}