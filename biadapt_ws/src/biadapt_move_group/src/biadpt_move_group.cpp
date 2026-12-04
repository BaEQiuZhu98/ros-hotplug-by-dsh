#include <rclcpp/rclcpp.hpp>

#include <rclcpp/logger.hpp>
#include <rclcpp/logging.hpp>

#include <biadapt_move_group/biadpt_move_two_arm_task.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_move_group");

int main(int argc, char** argv)
{
    rclcpp::init(argc, argv);
    rclcpp::NodeOptions node_options;
    node_options.automatically_declare_parameters_from_overrides(true);
    auto node = rclcpp::Node::make_shared("biadapt_move_group", node_options);
    std::thread thread([node] {rclcpp::spin(node);});

    biadapt_move_group::TwoArmTask task(node);
    task.run();

    rclcpp::shutdown();
    thread.join();
    return 0;
}