"""Tests for the planner's LLM worker handoff and timer polling."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
import threading
import time

from biadapt_orchestrator.action_session import SessionState
from biadapt_orchestrator.planner_node import PlannerNode


class BlockingLLM:
    """Block inside plan() until the test releases the worker."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def plan(self, messages, schema):
        del messages, schema
        self.entered.set()
        assert self.release.wait(timeout=2.0)
        return {'steps': []}


class FakeSession:
    """Minimal session double for timer polling."""

    def __init__(self, state=SessionState.RUNNING, terminal=False) -> None:
        self.state = state
        self.is_terminal = terminal
        self.finish_cancel_calls = 0

    def finish_cancel(self):
        self.finish_cancel_calls += 1
        return True


class FakeWorkflow:
    """Record plan result/failure callbacks."""

    def __init__(self) -> None:
        self.results = []
        self.failures = []

    def on_plan_result(self, session, raw_result, request):
        self.results.append((session, raw_result, request))

    def on_plan_failed(self, session, exc):
        self.failures.append((session, exc))


def make_node(llm):
    node = PlannerNode.__new__(PlannerNode)
    node._llm_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='test_planner')
    node.llm_ = llm
    node._plan_job = None
    return node


def stop_node(node):
    node._llm_pool.shutdown(wait=True, cancel_futures=True)


def test_submit_plan_job_does_not_block_ros_thread():
    """The HTTP call runs in a worker and the timer consumes its result."""
    llm = BlockingLLM()
    node = make_node(llm)
    session = FakeSession()
    workflow = FakeWorkflow()
    request = {
        'messages': [{'role': 'user', 'content': 'x'}],
        'prompt_hash': 'p',
        'schema_hash': 's',
    }
    try:
        started = time.monotonic()
        node.submit_plan_job(session, workflow, request)
        elapsed = time.monotonic() - started
        assert elapsed < 0.2
        assert llm.entered.wait(timeout=1.0)
        assert node._plan_job is not None
        node._poll_plan()
        assert workflow.results == []
        llm.release.set()
        node._plan_job['future'].result(timeout=2.0)
        node._poll_plan()
        assert len(workflow.results) == 1
        assert workflow.results[0][1] == {'steps': []}
    finally:
        stop_node(node)


def test_cancel_during_llm_finishes_session_not_workflow():
    """A canceling session is finalized when the worker returns."""
    node = make_node(BlockingLLM())
    future = Future()
    future.set_result({'steps': []})
    session = FakeSession(state=SessionState.CANCELING)
    workflow = FakeWorkflow()
    node._plan_job = {
        'future': future,
        'session': session,
        'workflow': workflow,
        'request': {},
    }
    try:
        node._poll_plan()
        assert session.finish_cancel_calls == 1
        assert workflow.results == []
    finally:
        stop_node(node)


def test_llm_worker_exception_goes_to_workflow():
    """A worker exception is delivered on the ROS thread."""
    node = make_node(BlockingLLM())
    future = Future()
    future.set_exception(RuntimeError('llm down'))
    session = FakeSession()
    workflow = FakeWorkflow()
    node._plan_job = {
        'future': future,
        'session': session,
        'workflow': workflow,
        'request': {},
    }
    try:
        node._poll_plan()
        assert len(workflow.failures) == 1
        assert 'llm down' in str(workflow.failures[0][1])
    finally:
        stop_node(node)


def test_terminal_session_ignores_worker_result():
    """A late result for an already terminal session is discarded."""
    node = make_node(BlockingLLM())
    future = Future()
    future.set_result({'steps': []})
    session = FakeSession(terminal=True)
    workflow = FakeWorkflow()
    node._plan_job = {
        'future': future,
        'session': session,
        'workflow': workflow,
        'request': {},
    }
    try:
        node._poll_plan()
        assert workflow.results == []
    finally:
        stop_node(node)
