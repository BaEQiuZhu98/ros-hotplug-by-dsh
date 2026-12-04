#include <std_msgs/msg/float64_multi_array.hpp>

#include <rclcpp/rclcpp.hpp>
#include <moveit_ros_planning_interface/moveit/move_group_interface/move_group_interface.hpp>

namespace biadapt_move_group
{

class TwoArmTask
{
public:
    TwoArmTask(rclcpp::Node::SharedPtr node);
    ~TwoArmTask() = default;
    void run();

private:
    void publishOpenGripper();
    void publishCloseGripper();
    void liftDualArm(const std::string& state);

    rclcpp::Node::SharedPtr node_;
    moveit::planning_interface::MoveGroupInterface left_arm_;
    moveit::planning_interface::MoveGroupInterface right_arm_;
    std::vector<rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr> pubs_;
};

}