#include <memory>
#include <thread>
#include <vector>

#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>

#include <biadapt_move_group/biadapt_arm_skill_action.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_move_group");

namespace biadapt_move_group
{

bool DualArmPickAction::validateGoal(const std::shared_ptr<const Goal>& goal)
{
    if (goal->object != "cube") {
        RCLCPP_ERROR(LOGGER, "invalid object %s when dual arm pick", goal->object.c_str());
        return false;
    }
    return true;
}

void DualArmPickAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    if (!task_->moveToNoTouchPose()) {
        result->result.success = false;
        result->result.message = "moveToNoTouchPose failed";
        goal_handle->abort(result);
        return;
    }
    if (!task_->openGripper()) {
        result->result.success = false;
        result->result.message = "openGripper failed";
        goal_handle->abort(result);
        return;
    }
    if (!task_->moveToTouchPose()) {
        result->result.success = false;
        result->result.message = "moveToTouchPose failed";
        goal_handle->abort(result);
        return;
    }
    if (!task_->closeGripper()) {
        result->result.success = false;
        result->result.message = "closeGripper failed";
        goal_handle->abort(result);
        return;
    }

    result->result.success = true;
    result->result.message = "pick done";
    goal_handle->succeed(result);
}

bool DualArmReleaseAction::validateGoal(const std::shared_ptr<const Goal>&)
{
    return true;
}

void DualArmReleaseAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    if (!task_->openGripper()) {
        result->result.success = false;
        result->result.message = "openGripper failed";
        goal_handle->abort(result);
        return;
    }
    result->result.success = true;
    result->result.message = "release done";
    goal_handle->succeed(result);
}

bool DualArmResetAction::validateGoal(const std::shared_ptr<const Goal>&)
{
    return true;
}

void DualArmResetAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    if (!task_->moveToNoTouchPose()) {
        result->result.success = false;
        result->result.message = "moveToNoTouchPose failed";
        goal_handle->abort(result);
        return;
    }
    if (!task_->moveToHome()) {
        result->result.success = false;
        result->result.message = "moveToHome failed";
        goal_handle->abort(result);
        return;
    }
    result->result.success = true;
    result->result.message = "reset done";
    goal_handle->succeed(result);
}

bool DualArmVerticalAction::validateGoal(const std::shared_ptr<const Goal>& goal)
{
    if (goal->direction != "up" && goal->direction != "down") {
        RCLCPP_ERROR(LOGGER, "invalid direction %s when arm vertical", goal->direction.c_str());
        return false;
    }
    return true;
}

void DualArmVerticalAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    const auto goal = goal_handle->get_goal();
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    bool isUp = goal->direction == "up";
    bool res = isUp ? task_->moveDualLift() : task_->moveDualLower();
    if (!res) {
        result->result.success = false;
        result->result.message = isUp ? "moveDualLift failed" : "moveDualLower failed";
        goal_handle->abort(result);
        return;
    }

    result->result.success = true;
    result->result.message = "vertical done";
    goal_handle->succeed(result);
}

bool WaitAction::validateGoal(const std::shared_ptr<const Goal>& goal)
{
    if (goal->duration > 10 || goal->duration < 0) {
        RCLCPP_ERROR(LOGGER, "duration %f is exceed", goal->duration);
        return false;
    }
    return true;
}

void WaitAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    std::this_thread::sleep_for(std::chrono::duration<double>(goal_handle->get_goal()->duration));
    result->result.success = true;
    result->result.message = "wait done";
    goal_handle->succeed(result);
    return;
}

bool NavigateToPoseAction::validateGoal(const std::shared_ptr<const Goal>&)
{
    return true;
}

void NavigateToPoseAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    // 先打桩实现
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    result->result.success = true;
    result->result.message = "stub done";
    goal_handle->succeed(result);
    return;
}

bool SingleArmPickAction::validateGoal(const std::shared_ptr<const Goal>& goal)
{
    if (goal->object != "composite") {
        RCLCPP_ERROR(LOGGER, "invalid object %s when single arm pick", goal->object.c_str());
        return false;
    }
    return true;
}

void SingleArmPickAction::executeAction(const std::shared_ptr<GoalHandle> & goal_handle)
{
    // 先打桩实现
    auto result = std::make_shared<Result>();
    fill_result_metadata(*result, goal_handle);
    if (goal_handle->is_canceling()) {
        result->result.success = false;
        result->result.message = "execute cancel";
        goal_handle->canceled(result);
        return;
    }

    result->result.success = true;
    result->result.message = "stub done";
    goal_handle->succeed(result);
    return;
}

}