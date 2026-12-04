#include <rclcpp/rclcpp.hpp>

#include <rclcpp/logger.hpp>
#include <rclcpp/logging.hpp>
#include <moveit/task_constructor/task.h> 

#include <biadapt_mtc/biadapt_move_cube_task.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_mtc");

int main(int argc, char** argv)
{
    rclcpp::init(argc, argv);
    rclcpp::NodeOptions node_options;
    node_options.automatically_declare_parameters_from_overrides(true);
    auto node = rclcpp::Node::make_shared("biadapt_mtc", node_options);
    std::thread thread([node] {rclcpp::spin(node);});

    const auto param_listener = std::make_shared<biadapt_move_cube::ParamListener>(node);
    const auto params = param_listener->get_params();
    biadapt_mtc::BiadaptMoveCube task("biadapt_move_cube");
    try
    {
        if (!task.init(node, params)) {
            RCLCPP_ERROR(LOGGER, "biadapt move cube init failed");
            return -1;
        }
        if (!task.plan()) {
            RCLCPP_ERROR(LOGGER, "biadapt move cube plan failed");
            return -1;
        }
        if (!task.execute()) {
            RCLCPP_ERROR(LOGGER, "biadapt move cube execute failed");
            return -1;
        }
    }
    catch (const moveit::task_constructor::InitStageException& e)
    {
        RCLCPP_ERROR_STREAM(LOGGER, "Exception: " << e);
        return -1;
    }

    rclcpp::shutdown();
    thread.join();
    return 0;
}