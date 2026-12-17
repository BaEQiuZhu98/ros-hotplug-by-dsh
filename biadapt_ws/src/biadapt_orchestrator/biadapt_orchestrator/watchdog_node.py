"""Independent runtime watchdog node and stop-request publisher."""

from __future__ import annotations

import time

from ament_index_python.packages import get_package_share_directory
from biadapt_skill.msg import (
    ExecutionHeartbeat,
    SafetyStopRequest,
    WatchdogStatus,
)
from controller_manager_msgs.msg import ControllerManagerActivity
from controller_manager_msgs.srv import ListControllers
from lifecycle_msgs.msg import State as LifecycleState
import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger
import tf2_ros
import yaml

from .watchdog_logic import HeartbeatView, WatchdogConfig, WatchdogLogic


class WatchdogNode(Node):

    def __init__(self) -> None:
        super().__init__('watchdog')
        self._load_config()
        self._logic = WatchdogLogic(self._config)

        self._heartbeats: dict[str, HeartbeatView] = {}
        self._controller_states: dict[str, bool] = {}
        self._controller_query_ok = False
        self._controller_query_future = None
        self._controller_query_started = 0.0
        self._joint_states_at: float | None = None
        self._joints_ok = False

        heartbeat_qos = QoSProfile(depth=50, reliability=ReliabilityPolicy.RELIABLE)
        self._heartbeat_sub = self.create_subscription(
            ExecutionHeartbeat, '/watchdog/heartbeat', self._on_heartbeat,
            heartbeat_qos,
        )
        activity_qos = QoSProfile(
            depth=20,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self._activity_sub = self.create_subscription(
            ControllerManagerActivity, '/controller_manager/activity',
            self._on_controller_activity, activity_qos,
        )
        self._joint_sub = self.create_subscription(
            JointState, '/joint_states', self._on_joint_states, 50,
        )
        self._tf_buffer = tf2_ros.Buffer(node=self)
        self._tf_listener = tf2_ros.TransformListener(self._tf_buffer, self)

        self._status_pub = self.create_publisher(
            WatchdogStatus, '/watchdog/health', self._status_qos(),
        )
        self._stop_pub = self.create_publisher(
            SafetyStopRequest, '/watchdog/stop_request', self._status_qos(),
        )
        self._controller_client = self.create_client(
            ListControllers, '/controller_manager/list_controllers',
        )
        self._reset_service = self.create_service(
            Trigger, '/watchdog/reset', self._on_reset,
        )

        self._last_logged_state = ''
        self._eval_timer = self.create_timer(0.1, self._evaluate)
        self._controller_timer = self.create_timer(
            self._controller_query_period_s, self._query_controller,
        )
        self.get_logger().info('watchdog started')

    def _load_config(self) -> None:
        share = get_package_share_directory('biadapt_orchestrator')
        path = f'{share}/config/watchdog.yaml'
        with open(path, encoding='utf-8') as handle:
            data = yaml.safe_load(handle)['watchdog']
        self._config = WatchdogConfig.from_dict(data)
        self._required_controllers = list(data.get('required_controllers', []))
        self._required_joints = set(data.get('required_joint_names', []))
        self._required_tf_frames = [
            (str(pair[0]), str(pair[1])) for pair in data.get('required_tf_frames', [])
        ]
        self._controller_query_period_s = float(
            data.get('controller_query_period_s', 1.0)
        )
        self._controller_query_timeout_s = float(
            data.get('controller_query_timeout_s', 0.5)
        )
        self._joint_states_timeout_s = float(data.get('joint_states_timeout_s', 0.2))
        self._tf_timeout_s = float(data.get('tf_timeout_s', 0.5))

    @staticmethod
    def _status_qos() -> QoSProfile:
        return QoSProfile(
            depth=50,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

    def _on_heartbeat(self, message: ExecutionHeartbeat) -> None:
        self._heartbeats[message.node_name] = HeartbeatView(
            node_name=message.node_name,
            active=bool(message.active),
            run_id=message.run_id,
            goal_id=message.goal_id,
            step_id=message.step_id,
            step_token=message.step_token,
            state=message.state,
            phase=message.phase,
            current_skill=message.current_skill,
            requested_duration_s=message.requested_duration_s,
            last_seen=time.monotonic(),
        )

    def _on_controller_activity(self, message: ControllerManagerActivity) -> None:
        for controller in message.controllers:
            self._controller_states[controller.name] = (
                controller.state.id == LifecycleState.PRIMARY_STATE_ACTIVE
            )

    def _on_joint_states(self, message: JointState) -> None:
        self._joint_states_at = time.monotonic()
        self._joints_ok = self._required_joints <= set(message.name)

    def _query_controller(self) -> None:
        now = time.monotonic()
        if self._controller_query_future is not None:
            if not self._controller_query_future.done():
                if now - self._controller_query_started > self._controller_query_timeout_s:
                    self._controller_query_ok = False
                return
            return
        if not self._controller_client.service_is_ready():
            self._controller_query_ok = False
            return
        self._controller_query_started = now
        self._controller_query_future = self._controller_client.call_async(
            ListControllers.Request()
        )
        self._controller_query_future.add_done_callback(
            self._on_controller_query
        )

    def _on_controller_query(self, future) -> None:
        try:
            response = future.result()
        except Exception:
            self._controller_query_ok = False
        else:
            self._controller_states = {
                controller.name: controller.state == 'active'
                for controller in response.controller
            }
            self._controller_query_ok = True
        finally:
            self._controller_query_future = None

    def _tf_ok(self) -> bool:
        now = self.get_clock().now()
        for target, source in self._required_tf_frames:
            try:
                transform = self._tf_buffer.lookup_transform(
                    target, source, rclpy.time.Time()
                )
            except Exception:
                return False
            stamp = rclpy.time.Time.from_msg(transform.header.stamp)
            if stamp.nanoseconds == 0:
                # Static transforms carry no meaningful age.
                continue
            if (now - stamp).nanoseconds / 1e9 > self._tf_timeout_s:
                return False
        return True

    def _evaluate(self) -> None:
        now = time.monotonic()
        controller_active = bool(self._required_controllers) and all(
            self._controller_states.get(name, False)
            for name in self._required_controllers
        )
        joints_fresh = (
            self._joint_states_at is not None
            and now - self._joint_states_at <= self._joint_states_timeout_s
            and self._joints_ok
        )
        decision = self._logic.evaluate(
            now,
            self._heartbeats,
            controller_active,
            self._controller_query_ok,
            joints_fresh,
            self._tf_ok(),
        )
        self._publish_status(decision)
        if decision.stop_requested:
            self._publish_stop(decision)
        if decision.state == 'alarm' and (
            self._last_logged_state != 'alarm' or decision.stop_requested
        ):
            self.get_logger().warning(
                f'watchdog alarm: {decision.reason_code} {decision.reason}'
            )
        self._last_logged_state = decision.state

    def _publish_status(self, decision) -> None:
        message = WatchdogStatus()
        message.header.stamp = self.get_clock().now().to_msg()
        message.state = decision.state
        message.healthy = decision.healthy
        message.run_id = decision.run_id
        message.goal_id = decision.goal_id
        message.reason_codes = list(decision.reasons)
        message.details = list(decision.details)
        self._status_pub.publish(message)

    def _publish_stop(self, decision) -> None:
        message = SafetyStopRequest()
        message.header.stamp = self.get_clock().now().to_msg()
        message.run_id = decision.run_id
        message.goal_id = decision.goal_id
        message.step_id = decision.step_id
        message.reason_code = decision.reason_code
        message.reason = decision.reason
        self._stop_pub.publish(message)

    def _on_reset(self, request, response):
        del request
        self._logic.reset(time.monotonic())
        response.success = True
        response.message = 'watchdog alarm reset'
        return response


def main() -> None:
    rclpy.init()
    node = WatchdogNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.destroy_node()
        except KeyboardInterrupt:
            pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
