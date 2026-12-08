#pragma once

#include <string>
#include <unordered_set>
#include <map>
#include <vector>

#include <std_msgs/msg/float64_multi_array.hpp>

#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>
#include <rclcpp/subscription.hpp>
#include <sensor_msgs/msg/joint_state.hpp>
#include <control_msgs/control_msgs/action/follow_joint_trajectory.hpp>
#include <moveit_ros_planning_interface/moveit/move_group_interface/move_group_interface.hpp>

namespace biadapt_move_group
{

class ArmTask
{
public:
    ArmTask(rclcpp::Node::SharedPtr node);
    ~ArmTask() = default;
    void run();
    bool moveToHome();
    bool moveToNoTouchPose();
    bool moveToTouchPose();
    bool moveDualLift();
    bool moveDualLower();
    bool closeGripper();
    bool openGripper();

private:
    void publishAllGripperEffort(double effort);
    bool moveDualArmToPose(const std::string& state);

    rclcpp::Node::SharedPtr node_;

    // arm
    moveit::planning_interface::MoveGroupInterface left_arm_;
    moveit::planning_interface::MoveGroupInterface right_arm_;
    rclcpp_action::Client<control_msgs::action::FollowJointTrajectory>::SharedPtr left_arm_client_;
    rclcpp_action::Client<control_msgs::action::FollowJointTrajectory>::SharedPtr right_arm_client_;

    // finger
    std::vector<rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr> finger_controller_pubs_;
    rclcpp::Subscription<sensor_msgs::msg::JointState>::SharedPtr joint_sub_;
    std::mutex joint_mutex_;
    std::map<std::string, double> finger_pos_;
    std::map<std::string, double> finger_vel_;
    std::map<std::string, double> finger_eff_;
    std::vector<std::string> finger_names_{
        "left_gripper_finger_l_joint", "left_gripper_finger_r_joint",
        "right_gripper_finger_l_joint", "right_gripper_finger_r_joint"
    };
    void updateFingerData(const sensor_msgs::msg::JointState::SharedPtr msg);
    bool waitFingerReady(double timeout_s, double threshold = 1e-3);
};

}