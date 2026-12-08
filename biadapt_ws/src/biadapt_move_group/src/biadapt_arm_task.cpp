#include <rclcpp_action/rclcpp_action.hpp>
#include <control_msgs/control_msgs/action/follow_joint_trajectory.hpp>

#include <biadapt_move_group/biadapt_arm_task.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_move_group");

namespace biadapt_move_group
{

ArmTask::ArmTask(rclcpp::Node::SharedPtr node)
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
        finger_controller_pubs_.push_back(
            node->create_publisher<std_msgs::msg::Float64MultiArray>("/" + c + "/commands", 10));
    }
    node_ = node;

    left_arm_client_ = rclcpp_action::create_client<control_msgs::action::FollowJointTrajectory>(
        node_, "/left_arm_controller/follow_joint_trajectory");
    right_arm_client_ = rclcpp_action::create_client<control_msgs::action::FollowJointTrajectory>(
        node_, "/right_arm_controller/follow_joint_trajectory");

    joint_sub_ = node->create_subscription<sensor_msgs::msg::JointState>(
        "/joint_states", rclcpp::QoS(10), std::bind(&ArmTask::updateFingerData, this, std::placeholders::_1));
}

void ArmTask::updateFingerData(const sensor_msgs::msg::JointState::SharedPtr msg)
{
    std::lock_guard<std::mutex> lock(joint_mutex_);
    for (size_t i = 0; i < msg->name.size(); i++) {
        if (std::find(finger_names_.begin(), finger_names_.end(), msg->name[i]) == finger_names_.end()) {
            continue;
        }
        if(i < msg->position.size()) finger_pos_[msg->name[i]] = msg->position[i];
        if(i < msg->velocity.size()) finger_vel_[msg->name[i]] = msg->velocity[i];
        if(i < msg->effort.size()) finger_eff_[msg->name[i]] = msg->effort[i];
    }
}

bool ArmTask::waitFingerReady(double timeout_s, double threshold)
{
    // 等待controller处理topic
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
    auto start = std::chrono::steady_clock::now();
    while (std::chrono::steady_clock::now() - start < std::chrono::duration<double>(timeout_s)) {
        std::lock_guard<std::mutex> lock(joint_mutex_);
        bool all_stopped = true;
        for (const auto& name : finger_names_) {
            if (std::abs(finger_vel_[name]) > threshold) {
                all_stopped = false;
                break;
            }
        }
        if (all_stopped) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }

    for (const auto& name : finger_names_) {
        if (std::abs(finger_vel_[name]) > threshold) {
            RCLCPP_ERROR(LOGGER, "finger %s vel %f is exceed threshold", name.c_str(), finger_vel_[name]);
        }
    }
    return false;
}

void ArmTask::publishAllGripperEffort(double effort)
{
    std_msgs::msg::Float64MultiArray msg;
    msg.data = {effort};
    for (auto& p : finger_controller_pubs_) p->publish(msg);
}

bool ArmTask::moveDualArmToPose(const std::string& state)
{
    moveit::planning_interface::MoveGroupInterface::Plan left_plan, right_plan;
    left_arm_.setNamedTarget("left_" + state);
    if (left_arm_.plan(left_plan) != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "left arm plan failed");
        return false;
    }
    right_arm_.setNamedTarget("right_" + state);
    if (right_arm_.plan(right_plan) != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "right arm plan failed");
        return false;
    }

    control_msgs::action::FollowJointTrajectory::Goal left_goal;
    left_goal.trajectory = left_plan.trajectory.joint_trajectory;
    control_msgs::action::FollowJointTrajectory::Goal right_goal;
    right_goal.trajectory = right_plan.trajectory.joint_trajectory;

    auto left_future = left_arm_client_->async_send_goal(left_goal);
    auto right_future = right_arm_client_->async_send_goal(right_goal);

    auto left_handle = left_future.get();
    if (!left_handle) {
        RCLCPP_ERROR(LOGGER, "left arm goal rejected");
        return false;
    }
    auto right_handle = right_future.get();
    if (!right_handle) {
        RCLCPP_ERROR(LOGGER, "right arm goal rejected");
        return false;
    }

    auto left_result_future = left_arm_client_->async_get_result(left_handle);
    auto right_result_future = right_arm_client_->async_get_result(right_handle);

    auto left_wrapped = left_result_future.get();
    auto right_wrapped = right_result_future.get();

    bool success = true;

    // 左臂
    if (left_wrapped.code != rclcpp_action::ResultCode::SUCCEEDED) {
        RCLCPP_ERROR(LOGGER, "left arm action failed, code=%d", static_cast<int>(left_wrapped.code));
        success = false;
    } else if (left_wrapped.result->error_code != control_msgs::action::FollowJointTrajectory::Result::SUCCESSFUL) {
        RCLCPP_ERROR(LOGGER, "left arm trajectory failed, error_code=%d, msg=%s",
            left_wrapped.result->error_code, left_wrapped.result->error_string.c_str());
        success = false;
    }

    // 右臂
    if (right_wrapped.code != rclcpp_action::ResultCode::SUCCEEDED) {
        RCLCPP_ERROR(LOGGER, "right arm action failed, code=%d", static_cast<int>(right_wrapped.code));
        success = false;
    } else if (right_wrapped.result->error_code != control_msgs::action::FollowJointTrajectory::Result::SUCCESSFUL) {
        RCLCPP_ERROR(LOGGER, "right arm trajectory failed, error_code=%d, msg=%s",
                    right_wrapped.result->error_code, right_wrapped.result->error_string.c_str());
        success = false;
    }

    if (!success) {
        return false;
    }

    RCLCPP_INFO(LOGGER, "dual arm lift done");
    return true;
}

bool moveToPose(moveit::planning_interface::MoveGroupInterface& arm_interface, std::string pose)
{
    arm_interface.setNamedTarget(pose);
    auto code = arm_interface.move();
    if (code != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "arm move failed, pose=%s, code=%d", pose.c_str(), code.val);
        return false;
    }
    return true;
}

bool ArmTask::moveToHome()
{
    return moveDualArmToPose("init_state");
}

bool ArmTask::moveToNoTouchPose()
{
    return moveDualArmToPose("no_touch_state");
}

bool ArmTask::moveToTouchPose()
{
    return moveDualArmToPose("touch_state");
}

bool ArmTask::moveDualLift()
{
    return moveDualArmToPose("touch_up_state");
}

bool ArmTask::moveDualLower()
{
    return moveDualArmToPose("touch_state");
}

bool ArmTask::closeGripper()
{
    publishAllGripperEffort(0.2);
    if (waitFingerReady(5) == false) {
        RCLCPP_ERROR(LOGGER, "close gripper wait stop timeout");
        return false;
    }
    return true;
}

bool ArmTask::openGripper()
{
    publishAllGripperEffort(-0.2);
    if (waitFingerReady(5) == false) {
        RCLCPP_ERROR(LOGGER, "open gripper wait stop timeout");
        return false;
    }
    return true;
}

}