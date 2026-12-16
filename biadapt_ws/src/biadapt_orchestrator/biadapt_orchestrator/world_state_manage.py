from biadapt_skill.msg import SkillSet, WorldState
from controller_manager_msgs.msg import ControllerManagerActivity
from lifecycle_msgs.msg import State as LifecycleState
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile

from . import contract_loader as Loader


class WorldStateManage:

    def __init__(self, node: Node, worldStateIsPub: bool):
        self.obj_state = WorldState.OBJ_INIT
        self.node = node

        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        if worldStateIsPub:
            self.world_state_pub_ = self.node.create_publisher(WorldState, '/world_state', qos)
            self.update_obj_state(WorldState.OBJ_INIT)
        else:
            self.world_state_sub_ = self.node.create_subscription(
                WorldState, '/world_state', self.world_state_cb, qos
            )

        self.controller_activity_sub_ = self.node.create_subscription(
            ControllerManagerActivity,
            '/controller_manager/activity',
            self.controller_activity_cb,
            qos,
        )
        self.controller_active_list_ = set()

        self.prefix = Loader.normalize_internal_prefix(node)
        self.skill_set_sub_ = self.node.create_subscription(
            SkillSet, self.prefix + '/skill_set', self.skill_list_cb, qos
        )
        self.available_skills_ = set()

    # obj state
    def update_obj_state(self, state: int):
        msg = WorldState()
        msg.obj_state = state
        self.obj_state = state
        self.world_state_pub_.publish(msg)

    def check_obj_state(self, state: int):
        return self.obj_state == state

    def world_state_cb(self, msg: WorldState):
        self.obj_state = msg.obj_state

    # controller state
    def controller_activity_cb(self, msg: ControllerManagerActivity):
        self.controller_active_list_ = {
            data.name
            for data in msg.controllers
            if data.state.id == LifecycleState.PRIMARY_STATE_ACTIVE
        }

    def check_controller_active_list(self, controller: str):
        return controller in self.controller_active_list_

    # skill state
    def skill_list_cb(self, msg: SkillSet):
        self.available_skills_ = {data.name for data in msg.skills}

    def check_skill_avaiable(self, skill: str):
        return skill in self.available_skills_
