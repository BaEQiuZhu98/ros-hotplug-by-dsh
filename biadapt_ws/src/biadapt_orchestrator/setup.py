import glob
import os

from setuptools import find_packages, setup

package_name = 'biadapt_orchestrator'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob.glob(os.path.join('config', '*.yaml'))),
        ('share/' + package_name + '/launch', glob.glob(os.path.join('launch', '*launch.py'))),
    ],
    install_requires=['setuptools', 'requests', 'pyyaml'],
    zip_safe=True,
    maintainer='root',
    maintainer_email='1095897362@qq.com',
    description='TODO: Package description',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'executor = biadapt_orchestrator.executor_node:main',
            'registry = biadapt_orchestrator.registry_node:main',
            'planner = biadapt_orchestrator.planner_node:main',
            'watchdog = biadapt_orchestrator.watchdog_node:main',
        ],
    },
)
