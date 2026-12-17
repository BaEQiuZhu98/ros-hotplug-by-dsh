#!/usr/bin/env python3
"""Run the fixed stage-4 sequence and archive its runtime records."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import rclpy
import yaml
from rclpy.action import ActionClient
from rclpy.node import Node

from biadapt_skill.action import ExecuteSkillSeq
from biadapt_skill.msg import SkillStep

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE_ROOT = ROOT / '.myfile' / 'Archive'
FIXED_STEPS = [
    ('navigate_to_pose', {'target': 'table_edge'}),
    ('dual_arm_pick', {'object': 'cube'}),
    ('dual_arm_vertical', {'direction': 'up'}),
    ('wait', {'duration': 1.0}),
    ('dual_arm_vertical', {'direction': 'down'}),
    ('wait', {'duration': 2.0}),
    ('dual_arm_vertical', {'direction': 'up'}),
    ('dual_arm_vertical', {'direction': 'down'}),
]
A_TOPICS = [
    '/joint_states',
    '/tf',
    '/tf_static',
    '/clock',
    '/controller_manager/activity',
    '/world_state',
    '/biadapt_internal/skill_set',
    '/left_arm_controller/controller_state',
    '/right_arm_controller/controller_state',
    '/left_gripper_finger_l_controller/commands',
    '/left_gripper_finger_r_controller/commands',
    '/right_gripper_finger_l_controller/commands',
    '/right_gripper_finger_r_controller/commands',
    '/diff_drive_controller/odom',
    '/diff_drive_controller/cmd_vel',
    '/scan',
    '/amcl_pose',
    '/rosout',
    '/diagnostics',
]
B_TOPICS = A_TOPICS + [
    '/rgbd_camera/image',
    '/rgbd_camera/depth_image',
    '/rgbd_camera/camera_info',
]
TRUTH_PATTERNS = [
    re.compile(r'/world/.*/pose/info'),
    re.compile(r'/world/.*/dynamic_pose/info'),
    re.compile(r'/world/.*/contact'),
    re.compile(r'ground_truth'),
    re.compile(r'/truth'),
    re.compile(r'/model/.*/pose'),
    re.compile(r'/gz/.*pose'),
]


class RunInvalidError(RuntimeError):
    """The run violates a precondition or contains invalid evidence."""


class RunInfrastructureError(RuntimeError):
    """The environment or launch failed before a valid result existed."""


def git_commit() -> str:
    """Read the current commit without invoking git."""
    head = (ROOT / '.git' / 'HEAD').read_text().strip()
    if head.startswith('ref:'):
        ref = head.split(':', 1)[1].strip()
        path = ROOT / '.git' / ref
        if path.exists():
            return path.read_text().strip()
    return head


def source_tree_sha256() -> str:
    """Hash the relevant source tree without invoking git."""
    digest = hashlib.sha256()
    roots = [ROOT / 'biadapt_ws' / 'src', ROOT / 'scripts']
    for root in roots:
        for path in sorted(root.rglob('*')):
            if not path.is_file() or any(
                part in {'__pycache__', '.pytest_cache'} for part in path.parts
            ):
                continue
            if path.suffix in {'.pyc', '.pyo'}:
                continue
            digest.update(str(path.relative_to(ROOT)).encode('utf-8'))
            digest.update(b'\0')
            digest.update(path.read_bytes())
            digest.update(b'\0')
    return digest.hexdigest()


def command_output(command: list[str]) -> str:
    """Return stdout from a short diagnostic command."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ''


def env_text(run_id: str, tier: str) -> str:
    """Describe the run environment and software versions."""
    lines = [
        f'run_id: {run_id}',
        f'date_utc: {datetime.now(timezone.utc).isoformat()}',
        f'host: {socket.gethostname()}',
        f'cwd: {ROOT}',
        f'python: {sys.version.split()[0]}',
        f'ros_distro: {os.environ.get("ROS_DISTRO", "")}',
        f'ros_domain_id: {os.environ.get("ROS_DOMAIN_ID", "")}',
        f'ros_home: {os.environ.get("ROS_HOME", "")}',
        f'recording_tier: {tier}',
        f'gazebo: {command_output(["gz", "sim", "--versions"]).splitlines()[:1]}',
        f'opencv: {command_output(["pkg-config", "--modversion", "opencv4"])}',
        f'git_sha: {git_commit()}',
        f'source_tree_sha256: {source_tree_sha256()}',
    ]
    return '\n'.join(lines) + '\n'


def copy_params(run_dir: Path) -> None:
    """Archive the baseline parameter files."""
    params_dir = run_dir / 'params'
    params_dir.mkdir()
    sources = {
        'biadapt_controller.yaml': ROOT / 'biadapt_ws/src/biadapt_description/config/biadapt_controller.yaml',
        'biadapt_skill.yaml': ROOT / 'biadapt_ws/src/biadapt_skill/config/biadapt_skill.yaml',
        'planner.yaml': ROOT / 'biadapt_ws/src/biadapt_orchestrator/config/planner.yaml',
    }
    for name, source in sources.items():
        if source.exists():
            (params_dir / name).write_bytes(source.read_bytes())


def cpu_sample() -> tuple[int, int]:
    """Return the first two aggregate CPU counters."""
    fields = Path('/proc/stat').read_text().splitlines()[0].split()[1:]
    values = [int(item) for item in fields]
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return sum(values), idle


class CpuSampler(threading.Thread):
    """Sample aggregate CPU usage during the action window."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.stop_event = threading.Event()
        self.samples: list[float] = []

    def run(self) -> None:
        previous = cpu_sample()
        while not self.stop_event.wait(0.5):
            current = cpu_sample()
            total = current[0] - previous[0]
            idle = current[1] - previous[1]
            if total > 0:
                self.samples.append(100.0 * (1.0 - idle / total))
            previous = current

    def stop(self) -> float | None:
        self.stop_event.set()
        if self.ident is not None:
            self.join(timeout=2.0)
        if not self.samples:
            return None
        return sum(self.samples) / len(self.samples)


def bag_metrics(bag_dir: Path) -> dict:
    """Extract basic performance measurements from the archive bag."""
    metadata_path = bag_dir / 'metadata.yaml'
    if not metadata_path.exists():
        return {}
    metadata = yaml.safe_load(metadata_path.read_text())
    info = metadata.get('rosbag2_bagfile_information', {})
    duration_ns = info.get('duration', {}).get('nanoseconds', 0)
    duration_s = duration_ns / 1e9
    metrics = {
        'bag_duration_s': duration_s,
        'bag_bytes': sum(p.stat().st_size for p in bag_dir.rglob('*') if p.is_file()),
    }
    if duration_s > 0:
        metrics['bag_rate_mb_s'] = round(metrics['bag_bytes'] / duration_s / 1e6, 3)
    try:
        import rosbag2_py
        from rclpy.serialization import deserialize_message
        from sensor_msgs.msg import JointState
        from rosgraph_msgs.msg import Clock

        reader = rosbag2_py.SequentialReader()
        reader.open(
            rosbag2_py.StorageOptions(uri=str(bag_dir), storage_id='mcap'),
            rosbag2_py.ConverterOptions('', ''),
        )
        reader.set_filter(rosbag2_py.StorageFilter(topics=[
            '/clock', '/rgbd_camera/image', '/joint_states'
        ]))
        clocks = []
        images = 0
        joint_stamps = []
        while reader.has_next():
            topic, data, _ = reader.read_next()
            if topic == '/clock':
                clocks.append(deserialize_message(data, Clock).clock.sec)
            elif topic == '/rgbd_camera/image':
                images += 1
            elif topic == '/joint_states':
                msg = deserialize_message(data, JointState)
                joint_stamps.append(msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9)
        if len(clocks) >= 2 and duration_s > 0:
            metrics['rtf'] = round((clocks[-1] - clocks[0]) / duration_s, 3)
        if duration_s > 0:
            metrics['camera_fps'] = round(images / duration_s, 2)
        if len(joint_stamps) >= 3:
            intervals = [
                joint_stamps[i] - joint_stamps[i - 1]
                for i in range(1, len(joint_stamps))
            ]
            intervals.sort()
            median = intervals[len(intervals) // 2]
            deviations = sorted(abs(value - median) for value in intervals)
            p99 = deviations[min(len(deviations) - 1, int(len(deviations) * 0.99))]
            metrics['joint_period_median_s'] = round(median, 6)
            metrics['joint_jitter_p99_s'] = round(p99, 6)
        metrics['detection_latency_s'] = None
        metrics['detection_latency_note'] = '5.5 检测器尚未实现'
    except Exception as exc:  # keep the archive usable if metrics fail
        metrics['metrics_error'] = str(exc)
    return metrics


def wait_for_action(name: str, timeout: float) -> bool:
    """Wait until an action server appears by watching ros2 action list."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        output = command_output(['ros2', 'action', 'list', '-t'])
        if name in output:
            return True
        time.sleep(1.0)
    return False


def controllers_are_active(output: str, names: tuple[str, ...]) -> bool:
    """Require each expected controller line to report active."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for name in names:
        if not any(name in line and 'active' in line for line in lines):
            return False
    return True


def wait_for_controllers(timeout: float) -> bool:
    """Wait until the expected controller names are reported active."""
    deadline = time.monotonic() + timeout
    names = (
        'joint_state_broadcaster', 'diff_drive_controller',
        'left_arm_controller', 'right_arm_controller',
    )
    while time.monotonic() < deadline:
        output = command_output(['ros2', 'control', 'list_controllers'])
        if controllers_are_active(output, names):
            return True
        time.sleep(1.0)
    return False


def preflight_errors() -> list[str]:
    """Check the workspace and confirm no old runtime nodes are alive."""
    errors = []
    required = [
        ROOT / 'biadapt_ws/src/biadapt_description/launch/run.launch.py',
        ROOT / 'biadapt_ws/src/biadapt_description/config/biadapt_world.xacro.sdf',
        ROOT / 'biadapt_ws/src/biadapt_skill/config/biadapt_skill.yaml',
        ROOT / 'biadapt_ws/src/biadapt_orchestrator/config/planner.yaml',
    ]
    for path in required:
        if not path.exists():
            errors.append(f'missing file: {path}')
    nodes = set(command_output(['ros2', 'node', 'list']).splitlines())
    stale = nodes & {'/skill_executor', '/biadapt_move_group'}
    if stale:
        errors.append('stale runtime nodes: ' + ', '.join(sorted(stale)))
    return errors


def node_subscription_topics() -> dict[str, set[str]]:
    """Read subscription topics from every currently visible ROS node."""
    result: dict[str, set[str]] = {}
    for node in sorted(command_output(['ros2', 'node', 'list']).splitlines()):
        info = command_output(['ros2', 'node', 'info', node])
        section = ''
        topics: set[str] = set()
        for raw_line in info.splitlines():
            line = raw_line.strip()
            if line in {
                'Subscriptions:', 'Publishers:', 'Service Servers:',
                'Service Clients:', 'Action Servers:', 'Action Clients:',
            }:
                section = line
                continue
            if section == 'Subscriptions:':
                match = re.match(r'(/\S+):', line)
                if match:
                    topics.add(match.group(1))
        if topics:
            result[node] = topics
    return result


def runtime_truth_violations() -> list[str]:
    """Return runtime node subscriptions that match truth topic patterns."""
    violations = []
    for node, topics in node_subscription_topics().items():
        for topic in sorted(topics):
            if any(pattern.search(topic) for pattern in TRUTH_PATTERNS):
                violations.append(f'{node}: {topic}')
    return violations


def run_batch(args) -> int:
    """Run independent full-stack runs in one batch."""
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    children = []
    environment = dict(os.environ)
    environment['STAGE4_BATCH_CHILD'] = '1'
    for index in range(args.repeat):
        child_run_id = (
            f's5-batch-{timestamp}-{index + 1:02d}-{uuid.uuid4().hex[:6]}'
        )
        command = [
            sys.executable, str(Path(__file__)),
            '--tier', args.tier,
            '--profile', args.profile,
            '--archive-root', str(args.archive_root),
            '--launch-timeout', str(args.launch_timeout),
            '--run-id', child_run_id,
        ]
        if args.no_gazebo:
            command.append('--no-gazebo')
        code = subprocess.run(command, env=environment, check=False).returncode
        children.append({'run_id': child_run_id, 'exit_code': code})
        time.sleep(5.0)
    args.archive_root.mkdir(parents=True, exist_ok=True)
    summary_path = args.archive_root / f'batch-{timestamp}.yaml'
    summary_path.write_text(yaml.safe_dump({
        'created_at': datetime.now(timezone.utc).isoformat(),
        'tier': args.tier,
        'profile': args.profile,
        'count': args.repeat,
        'children': children,
    }, allow_unicode=True, sort_keys=False))
    return 0 if all(item['exit_code'] == 0 for item in children) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', default='')
    parser.add_argument('--tier', choices=('A', 'B'), default='B')
    parser.add_argument('--profile', choices=('formal', 'debug'), default='formal')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--archive-root', type=Path, default=DEFAULT_ARCHIVE_ROOT)
    parser.add_argument('--launch-timeout', type=float, default=90.0)
    parser.add_argument('--no-gazebo', action='store_true')
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error('--repeat must be at least 1')
    if args.repeat > 1 and os.environ.get('STAGE4_BATCH_CHILD') != '1':
        return run_batch(args)

    run_id = args.run_id or (
        f's5-stage4-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-'
        f'{uuid.uuid4().hex[:6]}'
    )
    run_dir = args.archive_root / run_id
    if run_dir.exists():
        raise SystemExit(f'run directory already exists: {run_dir}')
    (run_dir / 'logs').mkdir(parents=True)
    (run_dir / 'truth_eval').mkdir()
    (run_dir / 'contact.jsonl').write_text('')
    copy_params(run_dir)
    (run_dir / 'env.txt').write_text(env_text(run_id, args.tier))
    (run_dir / 'git.txt').write_text(
        f'git_sha: {git_commit()}\n'
        f'source_tree_sha256: {source_tree_sha256()}\n'
    )
    prefix = '/biadapt_internal' if args.profile == 'formal' else ''
    expected_topics = B_TOPICS if args.tier == 'B' else A_TOPICS
    (run_dir / 'params.yaml').write_text(
        yaml.safe_dump({
            'launch': [
                'run_gazebo', 'run_moveit', 'run_move_group',
                'run_orchestrator', 'run_planner', 'run_nav2', 'run_slam',
                'run_rviz', 'use_sim_time', 'skill_internal_prefix', 'run_id',
            ],
            'copied': [
                'params/biadapt_controller.yaml',
                'params/biadapt_skill.yaml',
                'params/planner.yaml',
            ],
            'profile': args.profile,
            'skill_internal_prefix': prefix,
        }, allow_unicode=True, sort_keys=False)
    )
    (run_dir / 'data_sources.yaml').write_text(
        yaml.safe_dump({
            'runtime_topics': expected_topics,
            'truth_eval': [],
            'note': 'truth is not bridged into the runtime launch',
        }, allow_unicode=True, sort_keys=False)
    )

    preflight = {
        'reset_mode': 'fresh_launch',
        'errors': preflight_errors(),
        'profile': args.profile,
    }
    (run_dir / 'preflight.yaml').write_text(
        yaml.safe_dump(preflight, allow_unicode=True, sort_keys=False)
    )
    if preflight['errors']:
        result_payload = {
            'success': False,
            'status': 'invalid',
            'errors': preflight['errors'],
        }
        (run_dir / 'results.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
        (run_dir / 'invalid.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
        manifest = {
            'run_id': run_id,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'git_sha': git_commit(),
            'source_tree_sha256': source_tree_sha256(),
            'tier': args.tier,
            'profile': args.profile,
            'status': 'invalid',
            'preflight': preflight,
            'result': result_payload,
        }
        (run_dir / 'manifest.yaml').write_text(
            yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False)
        )
        return 2

    gazebo = 'false' if args.no_gazebo else 'true'
    launch_command = [
        'ros2', 'launch', 'biadapt_description', 'run.launch.py',
        f'run_gazebo:={gazebo}', 'run_moveit:=true', 'run_move_group:=true',
        'run_orchestrator:=true', 'run_planner:=false', 'run_nav2:=false',
        'run_slam:=false', 'run_rviz:=false', 'use_sim_time:=true',
        f'run_watchdog:={gazebo}',
        f'skill_internal_prefix:={prefix}', f'run_id:={run_id}',
    ]
    launch_log = (run_dir / 'logs' / 'launch.log').open('w')
    launch = subprocess.Popen(
        launch_command,
        stdout=launch_log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    bag = None
    bag_log = None
    node = None
    sampler = CpuSampler()
    result_payload = {'success': False, 'status': 'infrastructure_error'}
    action_started = None

    try:
        if not wait_for_action('/execute_skill_sequence', args.launch_timeout):
            if launch.poll() is not None:
                raise RunInfrastructureError(
                    f'launch exited with {launch.returncode} before action server'
                )
            raise RunInvalidError('executor action server did not become available')
        if not wait_for_controllers(30.0):
            raise RunInvalidError('expected controllers did not reach active state')
        violations = runtime_truth_violations()
        if violations:
            raise RunInvalidError(
                'runtime truth subscription detected: ' + ', '.join(violations)
            )
        available = set(command_output(['ros2', 'topic', 'list']).splitlines())
        topics = [topic for topic in expected_topics if topic in available]
        bag_log = (run_dir / 'logs' / 'bag.log').open('w')
        bag = subprocess.Popen(
            ['ros2', 'bag', 'record', '-s', 'mcap', '-o',
             str(run_dir / 'bag'), *topics],
            stdout=bag_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        time.sleep(2.0)
        action_started = time.monotonic()
        sampler.start()
        rclpy.init()
        node = Node('stage4_run_client')
        client = ActionClient(node, ExecuteSkillSeq, '/execute_skill_sequence')
        if not client.wait_for_server(timeout_sec=10.0):
            raise RunInvalidError('executor action server not ready')
        goal = ExecuteSkillSeq.Goal()
        goal.run_id = run_id
        for skill_name, params in FIXED_STEPS:
            step = SkillStep()
            step.skill_name = skill_name
            step.params_json = json.dumps(params)
            goal.steps.append(step)
        feedback = []
        future = client.send_goal_async(
            goal,
            feedback_callback=lambda msg: feedback.append({
                'run_id': msg.feedback.run_id,
                'goal_id': msg.feedback.goal_id,
                'step_id': msg.feedback.step_id,
                'current_skill': msg.feedback.current_skill,
            }),
        )
        rclpy.spin_until_future_complete(node, future, timeout_sec=10.0)
        handle = future.result()
        if handle is None or not handle.accepted:
            raise RunInvalidError('execute_skill_sequence goal was not accepted')
        result_future = handle.get_result_async()
        rclpy.spin_until_future_complete(node, result_future, timeout_sec=180.0)
        response = result_future.result()
        if response is None:
            raise RunInvalidError('no execute_skill_sequence result')
        result = response.result
        result_payload = {
            'success': bool(result.success),
            'status': 'success' if result.success else 'failure',
            'run_id': result.run_id,
            'goal_id': result.goal_id,
            'step_id': result.step_id,
            'failed_index': result.failed_index,
            'failed_skill': result.failed_skill,
            'failed_reason': result.failed_reason,
            'feedback': feedback,
        }
        (run_dir / 'results.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
        if result_payload['status'] == 'failure':
            (run_dir / 'failure.json').write_text(
                json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
            )
    except RunInvalidError as exc:
        result_payload = {
            'success': False,
            'status': 'invalid',
            'error': str(exc),
        }
        (run_dir / 'results.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
        (run_dir / 'invalid.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
    except Exception as exc:
        result_payload = {
            'success': False,
            'status': 'infrastructure_error',
            'error': str(exc),
        }
        (run_dir / 'results.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
        (run_dir / 'infrastructure.json').write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2) + '\n'
        )
    finally:
        try:
            cpu = sampler.stop()
        except Exception:
            cpu = None
        if node is not None:
            node.destroy_node()
            rclpy.shutdown()
        if bag is not None:
            try:
                os.killpg(bag.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                bag.wait(timeout=20)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(bag.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                bag.wait(timeout=5)
            if bag_log is not None:
                bag_log.close()
        try:
            os.killpg(launch.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
        try:
            launch.wait(timeout=20)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(launch.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            launch.wait(timeout=5)
        launch_log.close()
        metrics = bag_metrics(run_dir / 'bag') if (run_dir / 'bag').exists() else {}
        metrics['cpu_percent'] = None if cpu is None else round(cpu, 2)
        metrics['action_wall_s'] = (
            None if action_started is None
            else round(time.monotonic() - action_started, 3)
        )
        (run_dir / 'perf.json').write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2) + '\n'
        )
        manifest = {
            'run_id': run_id,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'git_sha': git_commit(),
            'source_tree_sha256': source_tree_sha256(),
            'tier': args.tier,
            'profile': args.profile,
            'skill_internal_prefix': prefix,
            'mode': 'fixed_sequence',
            'launch_command': launch_command,
            'action': 'ExecuteSkillSeq',
            'reset_mode': 'fresh_launch',
            'status': result_payload.get('status', 'infrastructure_error'),
            'result': result_payload,
            'bag': 'bag',
            'logs': 'logs',
            'truth_eval': 'truth_eval',
            'note': 'fixed stage-4 baseline; physical success is not assumed',
        }
        (run_dir / 'manifest.yaml').write_text(
            yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False)
        )
    return {
        'success': 0,
        'failure': 1,
        'invalid': 2,
        'infrastructure_error': 3,
    }.get(result_payload.get('status'), 3)


if __name__ == '__main__':
    raise SystemExit(main())
