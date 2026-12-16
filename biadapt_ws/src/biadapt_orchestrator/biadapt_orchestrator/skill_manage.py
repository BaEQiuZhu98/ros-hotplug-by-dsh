import json

from biadapt_skill.msg import SkillContract, WorldState
from rclpy.action import ActionClient
from rclpy.node import Node

from . import contract_loader as Loader
from .world_state_manage import WorldStateManage


class SkillManage:

    def __init__(self, node: Node, world_state: WorldStateManage):
        self.node_ = node

        if not node.has_parameter('skill_internal_prefix'):
            node.declare_parameter('skill_internal_prefix', '')
        self.prefix = Loader.normalize_internal_prefix(node)
        self.contracts: dict[str, SkillContract] = Loader.load_contracts(self.prefix)

        self.action_clients: dict[str, ActionClient] = {}
        self.action_types = {}
        for name, c in self.contracts.items():
            self.action_clients[name] = Loader.make_action_client(
                self.node_, c.action_type, c.action
            )
            self.action_types[name] = Loader.make_action_type(c.action_type)

        self.world_state = world_state
        self.preconditions_func_maps = {
            'map_loaded': self._check_stub,
            'localization_converged': self._check_stub,
            'left_arm_controller_active': self._check_arm_active,
            'right_arm_controller_active': self._check_arm_active,
            'target_object_reachable': self._check_object_state,
            'holding_object': self._check_object_state,
            'released_object': self._check_stub,
        }
        self.effort_func_maps = {
            'target_object_reachable': self._update_object_state,
            'holding_object': self._update_object_state,
            'released_object': self._update_object_state,
            'vertical_movement': self._check_stub,
            'at_home': self._check_stub,
        }

    def check_preconditions(self, skill_name, effect=None):
        preconditions = self.contracts[skill_name].preconditions
        for condition in preconditions:
            if effect and condition in effect:
                continue
            func = self.preconditions_func_maps.get(condition)
            if not func:
                return False, f'precondition {condition} is not satisfied'
            if not func(condition):
                return False, f'preconditions of {condition} is not match'
        return True, 'all preconditions is match'

    def _check_stub(self, preconditions):
        return True

    def _check_arm_active(self, arm_active):
        if arm_active == 'left_arm_controller_active':
            return self.world_state.check_controller_active_list('left_arm_controller')
        if arm_active == 'right_arm_controller_active':
            return self.world_state.check_controller_active_list('right_arm_controller')
        return False

    def _check_object_state(self, object_state):
        if object_state == 'target_object_reachable':
            return self.world_state.check_obj_state(WorldState.OBJ_REACHABLE)
        if object_state == 'holding_object':
            return self.world_state.check_obj_state(WorldState.OBJ_HANDLING)
        return False

    def update_effect(self, skill_name):
        effects = self.contracts[skill_name].effects
        self.node_._logger.info(f'update state, skill name is {skill_name}')
        for effect in effects:
            func = self.effort_func_maps.get(effect)
            if not func:
                continue
            func(effect)
        return

    def _update_object_state(self, effect):
        if effect == 'target_object_reachable':
            self.world_state.update_obj_state(WorldState.OBJ_REACHABLE)
        elif effect == 'holding_object':
            self.world_state.update_obj_state(WorldState.OBJ_HANDLING)
        elif effect == 'released_object':
            self.world_state.update_obj_state(WorldState.OBJ_REACHABLE)
        elif effect == 'move_away_object':
            self.world_state.update_obj_state(WorldState.OBJ_INIT)
        return

    def check_skill_params(self, skill_name: str, params: dict) -> tuple[bool, str]:
        schema_json = self.contracts[skill_name].params_json
        try:
            schema = json.loads(schema_json or '{}')
        except json.JSONDecodeError:
            return False, 'invalid params schema'
        if not isinstance(params, dict):
            return False, 'params must be an object'

        for key, spec in schema.items():
            if key not in params:
                return False, f'missing param {key}'
            value = params[key]
            ok, reason = self._check_one(key, value, spec)
            if not ok:
                return False, reason

        extra = set(params) - set(schema)
        if extra:
            return False, f'unknown params: {sorted(extra)}'

        return True, ''

    def _check_one(self, key, value, spec) -> tuple[bool, str]:
        t = spec.get('type')
        if t == 'string' and not isinstance(value, str):
            return False, f'{key} must be string'
        if t in ('double', 'float'):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return False, f'{key} must be number'
        if t in ('int', 'integer'):
            if isinstance(value, bool) or not isinstance(value, int):
                return False, f'{key} must be integer'
        if 'enum' in spec and value not in spec['enum']:
            return False, f'{key}={value!r} not in {spec["enum"]}'
        if t in ('double', 'float', 'int', 'integer'):
            if 'min' in spec and value < spec['min']:
                return False, f'{key}={value} < min {spec["min"]}'
            if 'max' in spec and value > spec['max']:
                return False, f'{key}={value} > max {spec["max"]}'
        return True, ''
