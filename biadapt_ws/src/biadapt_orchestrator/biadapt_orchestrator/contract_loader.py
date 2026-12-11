import os
import json
import importlib
import yaml

from rclpy.action import ActionClient

from ament_index_python.packages import get_package_share_directory
from biadapt_skill.msg import SkillContract

def load_contracts() -> dict[str, SkillContract]:
    pkg = get_package_share_directory('biadapt_skill')
    path = os.path.join(pkg, 'config', 'biadapt_skill.yaml')
    with open(path) as f:
        data = yaml.safe_load(f)['skills']
    return {name: build_contract(name, cfg) for name, cfg in data.items()}

def build_contract(name, cfg) -> SkillContract:
    c = SkillContract()
    c.name = name
    c.description = cfg['description']
    c.action = cfg['action']
    c.action_type = cfg.get('action_type', '')
    c.depends = cfg.get('depends', [])
    c.params_json = json.dumps(cfg.get('params', {}))
    c.preconditions = cfg.get('preconditions', [])
    c.effects = cfg.get('effects', [])
    c.cancel = cfg.get('cancel', True)
    return c

def make_action_client(node, action_type_str, action_name) -> ActionClient:
    pkg, iface, type_name = action_type_str.split('/')
    module = importlib.import_module(f'{pkg}.{iface}')
    action_type = getattr(module, type_name)
    return ActionClient(node, action_type, action_name)

def make_action_type(action_type_str : str):
    pkg, interface, type_name = action_type_str.split('/')
    module = importlib.import_module(f'{pkg}.{interface}')
    return getattr(module, type_name)