#include <string>
#include <vector>


#include <rclcpp/logger.hpp>
#include <rclcpp/logging.hpp>

#include <moveit/task_constructor/solvers/pipeline_planner.h>
#include <moveit/task_constructor/solvers/cartesian_path.h>
#include <moveit/task_constructor/solvers/joint_interpolation.h>
#include <moveit/task_constructor/stages/move_to.h>
#include <moveit/task_constructor/stages/current_state.h>
#include <moveit/task_constructor/stage.h>
#include <std_msgs/msg/float64_multi_array.hpp>

#include <biadapt_mtc/biadapt_move_cube_task.hpp>


static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_mtc");
namespace MTC = moveit::task_constructor;

namespace biadapt_mtc
{

struct FingerCommand
{
    rclcpp::Publisher<std_msgs::msg::Float64MultiArray>::SharedPtr pub;
    double effort;
};

class GripperCommand : public MTC::PropagatingEitherWay
{
public:
    GripperCommand(
        const std::string& name,
        const std::vector<std::string>& controllers,
        const std::vector<double>& efforts,
        rclcpp::Node::SharedPtr node)
        : MTC::PropagatingEitherWay(name)
        {
            if (controllers.size() != efforts.size()) {
                throw std::invalid_argument("controllers 与 effort 数量不一致");
            }
            for (size_t i = 0; i < controllers.size(); i++) {
                fingerCmd_.push_back({
                    node->create_publisher<std_msgs::msg::Float64MultiArray>("/" + controllers[i] + "/commands", 1),
                    efforts[i]
                });
            }
        }

    void computeForward(const MTC::InterfaceState& from) override
    {
        for (auto& cmd : fingerCmd_) {
            std_msgs::msg::Float64MultiArray msg;
            msg.data = {cmd.effort};
            RCLCPP_INFO(LOGGER, "GripperCommand: publishing effort %f", cmd.effort);
            cmd.pub->publish(msg);
        }

        rclcpp::sleep_for(std::chrono::milliseconds(500));

        MTC::InterfaceState to(from.scene());
        MTC::SubTrajectory tc;
        tc.setComment("gripper command");
        sendForward(from, std::move(to), std::move(tc));
    }

private:
    std::vector<FingerCommand> fingerCmd_;
};

bool BiadaptMoveCube::init(const rclcpp::Node::SharedPtr& node, const biadapt_move_cube::Params& params)
{
    
    RCLCPP_INFO(LOGGER, "Initializing task pipeline");
    task_.reset();
    task_.reset(new MTC::Task());

    MTC::Task& t = *task_;
    t.stages()->setName(task_name_);
    t.loadRobotModel(node);

    // auto pipeline_planner = std::make_shared<MTC::solvers::PipelinePlanner>(node);
    // auto cartesian_planner = std::make_shared<MTC::solvers::CartesianPath>(node);
    auto joint_planner = std::make_shared<MTC::solvers::JointInterpolationPlanner>();
    joint_planner->setMaxVelocityScalingFactor(0.2);
    joint_planner->setMaxAccelerationScalingFactor(0.2);

    // 初始位置
    {
        t.add(std::make_unique<MTC::stages::CurrentState>("current"));

        auto stage = std::make_unique<MTC::stages::MoveTo>("left_arm_init", joint_planner);
        stage->setGroup(params.left_arm_group_name);
        stage->setGoal(params.left_arm_pose_init);
        t.add(std::move(stage));
    }

    // 移动到接近位
    {
        auto stage = std::make_unique<MTC::stages::MoveTo>("left_arm_no_touch", joint_planner);
        stage->setGroup(params.left_arm_group_name);
        stage->setGoal(params.left_arm_pose_no_touch);
        t.add(std::move(stage));
    }
    {
        auto stage = std::make_unique<MTC::stages::MoveTo>("right_arm_no_touch", joint_planner);
        stage->setGroup(params.right_arm_group_name);
        stage->setGoal(params.right_arm_pose_no_touch);
        t.add(std::move(stage));
    }


    std::vector<std::string> finger_list{
        "left_gripper_finger_l_controller", "left_gripper_finger_r_controller",
        "right_gripper_finger_l_controller", "right_gripper_finger_r_controller"
    };
    std::vector<double> effort_open_list{
        -0.2, -0.2,
        -0.2, -0.2
    };
    std::vector<double> effort_close_list{
        0.2, 0.2,
        0.2, 0.2
    };
    // 夹爪张开
    {
        auto gripper_controller_cmd = std::make_unique<GripperCommand>("open_gripper", finger_list, effort_open_list, node);
        t.add(std::move(gripper_controller_cmd));
    }

    // 移动到夹取位
    {
        auto stage = std::make_unique<MTC::stages::MoveTo>("left_arm_touch", joint_planner);
        stage->setGroup(params.left_arm_group_name);
        stage->setGoal(params.left_arm_pose_touch);
        t.add(std::move(stage));
    }
    {
        auto stage = std::make_unique<MTC::stages::MoveTo>("right_arm_touch", joint_planner);
        stage->setGroup(params.right_arm_group_name);
        stage->setGoal(params.right_arm_pose_touch);
        t.add(std::move(stage));
    }

    // 夹爪夹住
    {
        auto gripper_controller_cmd = std::make_unique<GripperCommand>("close_gripper", finger_list, effort_close_list, node);
        t.add(std::move(gripper_controller_cmd));
    }

    // 上移物体
    // 下移物体
    // 夹爪松开
    // 移动到接近位
    // 移动到初始位
    return true;
}

bool BiadaptMoveCube::plan()
{
    moveit::core::MoveItErrorCode err_code = task_->plan();
    if (err_code != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "Task plan failed, error code: %d", err_code.val);
        return false;
    }
    RCLCPP_INFO(LOGGER, "Task plan succeeded");
    return true;
}

bool BiadaptMoveCube::execute()
{
    moveit::core::MoveItErrorCode err_code = task_->execute(*task_->solutions().front());
    if (err_code != moveit::core::MoveItErrorCode::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "Task execute failed, error code: %d", err_code.val);
        return false;
    }
    RCLCPP_INFO(LOGGER, "Task execute succeeded");
    return true;
}

}