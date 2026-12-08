#pragma once

#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>

#include <biadapt_move_group/biadapt_skill_action_utils.hpp>
#include <biadapt_move_group/biadapt_arm_task.hpp>

#include <biadapt_skill/action/dual_arm_pick.hpp>
#include <biadapt_skill/action/dual_arm_release.hpp>
#include <biadapt_skill/action/dual_arm_reset.hpp>
#include <biadapt_skill/action/dual_arm_vertical.hpp>
#include <biadapt_skill/action/navigate_to_pose.hpp>
#include <biadapt_skill/action/single_arm_pick.hpp>
#include <biadapt_skill/action/wait.hpp>

namespace biadapt_move_group
{

class DualArmPickAction : public SkillActionBase<biadapt_skill::action::DualArmPick>
{
public:
    DualArmPickAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("dual_arm_pick", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class DualArmReleaseAction : public SkillActionBase<biadapt_skill::action::DualArmRelease>
{
public:
    DualArmReleaseAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("dual_arm_release", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class DualArmResetAction : public SkillActionBase<biadapt_skill::action::DualArmReset>
{
public:
    DualArmResetAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("dual_arm_reset", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class DualArmVerticalAction : public SkillActionBase<biadapt_skill::action::DualArmVertical>
{
public:
    DualArmVerticalAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("dual_arm_vertical", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class NavigateToPoseAction : public SkillActionBase<biadapt_skill::action::NavigateToPose>
{
public:
    NavigateToPoseAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("navigate_to_pose", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class SingleArmPickAction : public SkillActionBase<biadapt_skill::action::SingleArmPick>
{
public:
    SingleArmPickAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("single_arm_pick", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

class WaitAction : public SkillActionBase<biadapt_skill::action::Wait>
{
public:
    WaitAction(rclcpp::Node::SharedPtr node,
        biadapt_move_group::SkillExecutor& executor, std::shared_ptr<biadapt_move_group::ArmTask> task)
        : SkillActionBase("wait", node, executor), task_(task) {}

protected:
    bool validateGoal(const std::shared_ptr<const Goal>& goal) override;
    void executeAction(const std::shared_ptr<GoalHandle> & goal_handle) override;

private:
    std::shared_ptr<biadapt_move_group::ArmTask> task_;
};

}