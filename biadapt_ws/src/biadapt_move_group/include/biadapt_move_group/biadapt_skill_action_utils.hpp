#pragma once

#include <memory>
#include <functional>
#include <thread>
#include <queue>
#include <mutex>
#include <condition_variable>

#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>


namespace biadapt_move_group
{

static const rclcpp::Logger LOGGER = rclcpp::get_logger("biadapt_move_group");


class SkillExecutor
{
public:
    SkillExecutor() : running_(true), worker_(std::thread([this] { loop(); })) {}
    ~SkillExecutor() { stop(); }

    void push(std::function<void()> task)
    {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            queue_.push(std::move(task));
        }
        cv_.notify_one();
    }

    void stop()
    {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (!running_) return;
            running_ = false;
        }
        cv_.notify_all();
        if (worker_.joinable()) {
            worker_.join();
        }
    }
private:
    std::queue<std::function<void()>> queue_;
    std::mutex mutex_;
    std::condition_variable cv_;
    bool running_;
    std::thread worker_;
    void loop()
    {
        while (true) {
            std::function<void()> task;
            {
                std::unique_lock<std::mutex> lock(mutex_);
                cv_.wait(lock, [this]{ return !running_ || !queue_.empty(); });
                if (!running_ && queue_.empty()) break;
                task = std::move(queue_.front());
                queue_.pop();
            }
            task();
        }
    }
};

inline std::string resolve_skill_action_name(
    const std::string& prefix, const std::string& action_name)
{
    if (prefix.empty()) {
        return action_name;
    }

    std::string p = prefix;
    while (p.size() > 1 && p.back() == '/') {
        p.pop_back();
    }
    if (p.front() != '/') {
        p.insert(p.begin(), '/');
    }
    if (p == "/") {
        return action_name;
    }

    std::string n = action_name;
    while (!n.empty() && n.front() == '/') {
        n.erase(n.begin());
    }
    if (n.empty()) {
        return p;
    }
    return p + "/" + n;
}

template <typename ActionT>
class SkillActionBase
{
public:
    using Goal = typename ActionT::Goal;
    using GoalHandle = rclcpp_action::ServerGoalHandle<ActionT>;
    using Result = typename ActionT::Result;
    using Feedback = typename ActionT::Feedback;

    SkillActionBase(
        const std::string& action_name, rclcpp::Node::SharedPtr node, biadapt_move_group::SkillExecutor& executor)
        : action_name_(action_name), node_(node), executor_(executor)
    {
        if (!node_->has_parameter("skill_internal_prefix")) {
            node_->declare_parameter<std::string>("skill_internal_prefix", "");
        }
        const std::string prefix = node_->get_parameter("skill_internal_prefix").as_string();
        action_name_ = resolve_skill_action_name(prefix, action_name_);

        using namespace std::placeholders;
        action_server_ = rclcpp_action::create_server<ActionT>(
            node_, action_name_,
            std::bind(&SkillActionBase::handleGoal, this, _1, _2),
            std::bind(&SkillActionBase::handleCancel, this, _1),
            std::bind(&SkillActionBase::handleAccepted, this, _1));
    }
    virtual ~SkillActionBase() = default;

protected:
    virtual bool validateGoal(const std::shared_ptr<const Goal>& goal) = 0;
    virtual void executeAction(const std::shared_ptr<GoalHandle>& goal_handle) = 0;

    void fill_result_metadata(Result& result, const std::shared_ptr<GoalHandle>& goal_handle)
    {
        result.result.run_id = goal_handle->get_goal()->run_id;
        result.result.goal_id = rclcpp_action::to_string(goal_handle->get_goal_id());
        result.result.step_id = goal_handle->get_goal()->step_id;
    }

private:
    std::string action_name_;
    rclcpp::Node::SharedPtr node_;
    biadapt_move_group::SkillExecutor& executor_;
    typename rclcpp_action::Server<ActionT>::SharedPtr action_server_;

    void publish_feedback(const std::shared_ptr<GoalHandle>& goal_handle, const std::string& status)
    {
        auto feedback = std::make_shared<Feedback>();
        feedback->status = status;
        feedback->run_id = goal_handle->get_goal()->run_id;
        feedback->goal_id = rclcpp_action::to_string(goal_handle->get_goal_id());
        feedback->step_id = goal_handle->get_goal()->step_id;
        goal_handle->publish_feedback(feedback);
    }

    rclcpp_action::GoalResponse handleGoal(const rclcpp_action::GoalUUID& goal_uuid, std::shared_ptr<const Goal> goal)
    {
        if (validateGoal(goal) == false) {
            RCLCPP_ERROR(LOGGER, "%s Get invalid goal object [run_id=%s][goal_id=%s][step_id=%d]", action_name_.c_str(), goal->run_id.c_str(), rclcpp_action::to_string(goal_uuid).c_str(), goal->step_id);
            return rclcpp_action::GoalResponse::REJECT;
        }
        RCLCPP_INFO(LOGGER, "%s received request to handle goal success [run_id=%s][goal_id=%s][step_id=%d]", action_name_.c_str(), goal->run_id.c_str(), rclcpp_action::to_string(goal_uuid).c_str(), goal->step_id);
        return rclcpp_action::GoalResponse::ACCEPT_AND_EXECUTE;
    }
    rclcpp_action::CancelResponse handleCancel(const std::shared_ptr<GoalHandle>& goal_handle)
    {
        RCLCPP_INFO(LOGGER, "%s received request to cancel goal [run_id=%s][goal_id=%s][step_id=%d]", action_name_.c_str(), goal_handle->get_goal()->run_id.c_str(), rclcpp_action::to_string(goal_handle->get_goal_id()).c_str(), goal_handle->get_goal()->step_id);
        return rclcpp_action::CancelResponse::ACCEPT;
    }
    void handleAccepted(const std::shared_ptr<GoalHandle>& goal_handle)
    {
        RCLCPP_INFO(LOGGER, "%s received request to accpetd goal [run_id=%s][goal_id=%s][step_id=%d]", action_name_.c_str(), goal_handle->get_goal()->run_id.c_str(), rclcpp_action::to_string(goal_handle->get_goal_id()).c_str(), goal_handle->get_goal()->step_id);
        publish_feedback(goal_handle, "accepted");
        executor_.push([this, goal_handle] { executeAction(goal_handle); });
    }
};

}