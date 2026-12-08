#include <rclcpp/rclcpp.hpp>
#include <rclcpp/logger.hpp>
#include <rclcpp/logging.hpp>

#include <biadapt_move_group/biadapt_arm_skill_action.hpp>
#include <biadapt_move_group/biadapt_arm_task.hpp>
#include <biadapt_move_group/biadapt_skill_action_utils.hpp>

int main(int argc, char** argv)
{
    rclcpp::init(argc, argv);
    rclcpp::NodeOptions node_options;
    node_options.automatically_declare_parameters_from_overrides(true);
    auto node = rclcpp::Node::make_shared("biadapt_move_group", node_options);

    {
        auto task = std::make_shared<biadapt_move_group::ArmTask>(node);
        biadapt_move_group::SkillExecutor executor;
        biadapt_move_group::DualArmPickAction dual_arm_pick(node, executor, task);
        biadapt_move_group::DualArmReleaseAction dual_arm_release(node, executor, task);
        biadapt_move_group::DualArmResetAction dual_arm_reset(node, executor, task);
        biadapt_move_group::DualArmVerticalAction dual_arm_vertical(node, executor, task);
        biadapt_move_group::NavigateToPoseAction navigate_to_pose(node, executor, task);
        biadapt_move_group::WaitAction wait(node, executor, task);
        rclcpp::spin(node);
        executor.stop();
    }

    rclcpp::shutdown();
    return 0;
}