from biadapt_skill.msg import SkillSet
from biadapt_skill.srv import ConfigSkill
import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile

from . import contract_loader as Loader


class RegistryNode(Node):

    def __init__(self):
        super().__init__('skill_registry')
        self.prefix = Loader.normalize_internal_prefix(self)
        self.skills_ = Loader.load_contracts(self.prefix)
        self.available_ = set(self.skills_.keys())

        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.skill_set_pub_ = self.create_publisher(SkillSet, self.prefix + '/skill_set', qos)
        self.config_skill_srv_ = self.create_service(
            ConfigSkill, self.prefix + '/config_skill', self.handle_set_skill
        )

        self.pub_cur_skill_set()

    def pub_cur_skill_set(self):
        msg = SkillSet()
        msg.skills = [self.skills_[n] for n in sorted(self.available_)]
        self.skill_set_pub_.publish(msg)

    def handle_set_skill(self, req, resp: ConfigSkill.Response):
        if req.skill_name not in self.skills_.keys():
            resp.success = False
            resp.message = f'invalid skill name {req.skill_name}'
            return resp

        self._logger.info(f'config skill, name is {req.skill_name}, enabled is {req.enabled}')
        if req.enabled:
            self.available_.add(req.skill_name)
        else:
            self.available_.discard(req.skill_name)
        self.pub_cur_skill_set()
        resp.success = True
        return resp


def main():
    rclpy.init()
    node = RegistryNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f'Error: {e}')
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
