#include <string>

#include <rclcpp/node.hpp>
#include <moveit/task_constructor/task.h>

#include <biadapt_mtc/biadapt_move_cube_parameters.hpp>

namespace biadapt_mtc
{

class BiadaptMoveCube
{
public:
    BiadaptMoveCube(const std::string& task_name) : task_name_(task_name) {};
    ~BiadaptMoveCube() = default;

    bool init(const rclcpp::Node::SharedPtr& node, const biadapt_move_cube::Params& params);
    bool plan();
    bool execute();
private:
    std::string task_name_;
    moveit::task_constructor::TaskPtr task_;
};

}