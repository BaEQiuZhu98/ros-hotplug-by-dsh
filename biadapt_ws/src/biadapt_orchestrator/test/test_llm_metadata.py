"""Tests for DeepSeek response metadata extraction without network access."""

import json

from biadapt_orchestrator.llm.base import LLMConfig
from biadapt_orchestrator.llm.deepseek import DeepSeekClient


class FakeResponse:
    """Small response double exposing only the JSON payload."""

    def __init__(self, payload):
        """Store the payload."""
        self.payload = payload

    def json(self):
        """Return the stored payload."""
        return self.payload


def test_extract_content_captures_response_metadata():
    """Capture response id, actual model, usage and finish reason."""
    client = DeepSeekClient.__new__(DeepSeekClient)
    client._last_response_metadata = {}
    payload = {
        'id': 'resp-1',
        'model': 'deepseek-chat-2026',
        'usage': {
            'prompt_tokens': 10,
            'completion_tokens': 5,
            'total_tokens': 15,
        },
        'choices': [
            {'message': {'content': '{"steps": []}'}, 'finish_reason': 'stop'}
        ],
    }

    content = client._extract_content(FakeResponse(payload))

    assert json.loads(content) == {'steps': []}
    assert client._last_response_metadata == {
        'response_id': 'resp-1',
        'model': 'deepseek-chat-2026',
        'usage': {
            'prompt_tokens': 10,
            'completion_tokens': 5,
            'total_tokens': 15,
        },
        'finish_reason': 'stop',
    }


def test_plan_exposes_last_metadata():
    """Expose the last request metadata after a successful plan call."""
    client = DeepSeekClient.__new__(DeepSeekClient)
    client.cfg = LLMConfig(api_key='test-key', temperature=0.2)

    def fake_post(body):
        """Simulate a successful response with metadata."""
        client._last_response_metadata = {
            'response_id': 'resp-2',
            'model': 'actual-model',
            'usage': {
                'prompt_tokens': 3,
                'completion_tokens': 4,
                'total_tokens': 7,
            },
            'finish_reason': 'stop',
        }
        return '{"steps": []}'

    client._post_with_retry = fake_post

    assert client.plan([{'role': 'user', 'content': 'x'}], {}) == {'steps': []}
    metadata = client.last_metadata
    assert metadata['model'] == 'actual-model'
    assert metadata['response_id'] == 'resp-2'
    assert metadata['total_tokens'] == 7
    assert metadata['finish_reason'] == 'stop'
    assert metadata['temperature'] == 0.2
    assert 'request_time' in metadata
    assert metadata['latency_ms'] >= 0
