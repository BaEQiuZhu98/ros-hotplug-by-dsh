import json
from typing import Optional
from enum import Enum, auto

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient, ActionServer
from rclpy.action.server import ServerGoalHandle
from rclpy.qos import QoSProfile, DurabilityPolicy
from rclpy.task import Future
from action_msgs.msg import GoalStatus


from controller_manager_msgs.msg import ControllerManagerActivity
from lifecycle_msgs.msg import State as LifecycleState
from biadapt_skill.msg import SkillSet, SkillStep, SkillContract, SkillResult
from biadapt_skill.action import ExecuteSkillSeq
from . import contract_loader as Loader

class State(Enum):
    INIT = auto()
    REACHABLE = auto()
    HANDLING = auto()

class ExecutorNode(Node):
    def __init__(self):
        super().__init__('skill_executor')
        self.contracts : dict[str, SkillContract] = Loader.load_contracts()
        self.available_skills_ = set()

        self.clients_: dict[str, ActionClient] = {}
        self.action_types_ = {}
        for name, c in self.contracts.items():
            self.clients_[name] = Loader.make_action_client(self, c.action_type, c.action)
            self.action_types_[name] = Loader.make_action_type(c.action_type)

        self.goal_handle_ : Optional[ServerGoalHandle] = None
        self.completion_future_ : Optional[Future] = None
        self.steps_ : list[SkillStep] = []
        self.index_ = 0

        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.skill_set_sub_ = self.create_subscription(SkillSet, '/skill_set', self.skill_list_cb, qos)
        self.executor_srv_ = ActionServer(self, ExecuteSkillSeq, '/execute_skill_sequence', self.execute_cb)

        self.controller_activity_sub_ = self.create_subscription(
            ControllerManagerActivity, '/controller_manager/activity', self.controller_activity_cb, qos)
        self.controller_active_list_ = ()
        self.object_state = State.INIT
        self.preconditions_func_maps = {
            'map_loaded' : self._check_stub,
            'localization_converged' : self._check_stub,
            'left_arm_controller_active' :self._check_arm_active,
            'right_arm_controller_active' : self._check_arm_active,
            'target_object_reachable' : self._check_object_state,
            'holding_object' : self._check_object_state,
            'released_object' : self._check_stub,
        }
        self.effort_func_maps = {
            'target_object_reachable' : self._update_object_state,
            'holding_object' : self._update_object_state,
            'released_object' : self._update_object_state,
            'vertical_movement' : self._check_stub,
            'at_home' : self._check_stub,
        }

    # 外部回调
    def skill_list_cb(self, msg : SkillSet):
        self.available_skills_ = {data.name for data in msg.skills}

    async def execute_cb(self, goal_handle : ServerGoalHandle):
        if self.goal_handle_ is not None:
            result = ExecuteSkillSeq.Result()
            result.success = False
            result.failed_reason = 'executor is busy'
            goal_handle.abort()
            return
        self.goal_handle_ = goal_handle
        self.steps_ = goal_handle.request.steps
        self.index_ = 0
        self.completion_future_ = Future()
        future = self.completion_future_
        self._run_next()
        return await future

    # 成功 失败 取消 反馈
    def _succeed(self):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = True
        self._finish(result)

    def _abort(self, reason : str):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index_
        result.failed_skill = self.steps_[self.index_].skill_name
        result.failed_reason = f"{result.failed_skill} is exectue failed, reason: {reason}"
        self._logger.error(result.failed_reason)
        self._finish(result)

    def _on_canceled(self):
        if self.goal_handle_ is None:
            return
        result = ExecuteSkillSeq.Result()
        result.success = False
        result.failed_index = self.index_
        result.failed_skill = self.steps_[self.index_].skill_name
        result.failed_reason = f"{result.failed_skill} is canceled"
        self._logger.warn(result.failed_reason)
        self._finish(result)

    def _finish(self, result):
        goal_handle = self.goal_handle_
        future = self.completion_future_
        self.goal_handle_ = None
        self.completion_future_ = None
        if goal_handle:
            if result.success:
                goal_handle.succeed()
            else:
                goal_handle.abort()
        if future and not future.done():
            future.set_result(result)

    def _feedback(self):
        if self.goal_handle_ is None:
            return
        fb = ExecuteSkillSeq.Feedback()
        fb.current_index = self.index_
        fb.current_skill = self.steps_[self.index_].skill_name
        self.goal_handle_.publish_feedback(fb)

    # 状态机
    def _run_next(self):
        if self.index_ >= len(self.steps_):
            self._succeed()
            return
        step = self.steps_[self.index_]
        if self.goal_handle_ and self.goal_handle_.is_cancel_requested:
            return self._on_canceled()
        if step.skill_name not in self.available_skills_:
            return self._abort(f"not support skill name {step.skill_name}")
        is_ok, reason = self._check_preconditions(step.skill_name)
        if not is_ok:
            return self._abort(reason)
        self._call_skill(step.skill_name, step.params_json)

    def _on_skill_done(self):
        self._update_state(self.steps_[self.index_].skill_name)
        self._feedback()
        self.index_ += 1
        if self.index_ > len(self.steps_):
            return self._abort(f"invalid index {self.index_}")
        self._run_next()

    # skill异步调用链
    def _call_skill(self, skill_name : str, skill_params : str):
        client = self.clients_[skill_name]
        if not client.wait_for_server(timeout_sec=5):
            return self._abort('action server unavailable')
        self._logger.info(f"exectue skill, name is {skill_name}, params is {skill_params}")
        try:
            goal = self._build_goal(skill_name, skill_params)
        except Exception as e:
            return self._abort(f'build goal failed: {e}')
        future : Future = client.send_goal_async(goal)
        future.add_done_callback(self._on_goal_response)

    def _on_goal_response(self, future : Future):
        try:
            goal_handle = future.result()
        except Exception as e:
            return self._abort(f'_on_goal_response goal response failed: {e}')
        if goal_handle is None or not goal_handle.accepted:
            return self._abort('goal rejected')
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._on_result)

    def _on_result(self, future : Future):
        try:
            response = future.result()
        except Exception as e:
            return self._abort(f'_on_result goal response failed: {e}')
        if response is None:
            return self._abort('empty result response')
        if response.status == GoalStatus.STATUS_CANCELED:
            return self._on_canceled()

        result : SkillResult = response.result.result
        reason = result.message or f'action aborted, status={response.status}'
        if not result.success:
            return self._abort(reason)
        self._on_skill_done()

    def _build_goal(self, skill_name : str, skill_params : str):
        action_type = self.action_types_[skill_name]
        goal = action_type.Goal()
        params = json.loads(skill_params or '{}')
        for key, value in params.items():
            if key not in goal.get_fields_and_field_types():
                raise ValueError(f'{skill_name}: unknown field {key}')
            setattr(goal, key, value)
        return goal

    # 世界状态处理
    def controller_activity_cb(self, msg : ControllerManagerActivity):
        self.controller_active_list_ = {
            data.name for data in msg.controllers if data.state.id == LifecycleState.PRIMARY_STATE_ACTIVE}

    def _check_preconditions(self, skill_name):
        preconditions = self.contracts[skill_name].preconditions
        for condition in preconditions:
            func = self.preconditions_func_maps.get(condition)
            if not func:
                return False, f"precondition {condition} is not satisfied"
            if func(condition) != True:
                return False, f"preconditions of {condition} is not match"
        return True, "all preconditions is match"

    def _check_stub(self, preconditions):
        return True

    def _check_arm_active(self, arm_active):
        if arm_active == 'left_arm_controller_active':
            return 'left_arm_controller' in self.controller_active_list_
        if arm_active == 'right_arm_controller_active':
            return 'right_arm_controller' in self.controller_active_list_
        return False

    def _check_object_state(self, object_state):
        if object_state == 'target_object_reachable':
            return self.object_state == State.REACHABLE
        if object_state == 'holding_object':
            return self.object_state == State.HANDLING
        return False

    def _update_state(self, skill_name):
        effects = self.contracts[skill_name].effects
        self._logger.info(f"update state, skill name is {skill_name}")
        for effect in effects:
            func = self.effort_func_maps.get(effect)
            if not func:
                continue
            func(effect)
        return

    def _update_object_state(self, effect):
        if effect == 'target_object_reachable':
            self.object_state = State.REACHABLE
        if effect == 'holding_object':
            self.object_state = State.HANDLING
        if effect == 'released_object':
            self.object_state = State.INIT
        return


def main():
    rclpy.init()
    node = ExecutorNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()