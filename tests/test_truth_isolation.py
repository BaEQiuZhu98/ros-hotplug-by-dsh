"""Static checks that runtime launch files do not bridge Gazebo truth."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCH_ROOT = ROOT / 'biadapt_ws' / 'src'
BRIDGE_TOPIC = re.compile(r"'(/[^']+?)@[^']+'")
TRUTH_PATTERNS = (
    re.compile(r'/world/.*/pose/info'),
    re.compile(r'/world/.*/dynamic_pose/info'),
    re.compile(r'/world/.*/contact'),
    re.compile(r'ground_truth'),
    re.compile(r'/truth'),
    re.compile(r'/model/.*/pose'),
    re.compile(r'/gz/.*pose'),
)


def bridged_topics(text: str) -> set[str]:
    """Return ROS topic names that appear as ros_gz_bridge arguments."""
    return set(BRIDGE_TOPIC.findall(text))


def truth_topics(text: str) -> set[str]:
    """Return bridged topics that look like simulator truth."""
    topics = bridged_topics(text)
    return {
        topic for topic in topics
        if any(pattern.search(topic) for pattern in TRUTH_PATTERNS)
    }


def runtime_launch_files() -> list[Path]:
    """Return launch files that are not the separate truth-evaluation launch."""
    return [
        path
        for path in sorted(LAUNCH_ROOT.glob('**/launch/*.py'))
        if 'truth' not in path.name.lower()
    ]


class TruthIsolationTest(unittest.TestCase):
    def test_runtime_launch_does_not_bridge_truth(self) -> None:
        violations = []
        for path in runtime_launch_files():
            for topic in truth_topics(path.read_text(encoding='utf-8')):
                violations.append(f'{path.relative_to(ROOT)}: {topic}')
        self.assertEqual(
            violations,
            [],
            'runtime launch bridges simulator truth: ' + ', '.join(violations),
        )

    def test_truth_topic_patterns_catch_bad_bridge(self) -> None:
        sample = (
            "arguments=['/world/biadapt/pose/info@ros_gz_interfaces/msg/Pose_V[gz.msgs.Pose_V']"
        )
        self.assertEqual(truth_topics(sample), {'/world/biadapt/pose/info'})

    def test_clock_is_not_treated_as_truth(self) -> None:
        sample = (
            "arguments=['/world/biadapt/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock']"
        )
        self.assertEqual(truth_topics(sample), set())
