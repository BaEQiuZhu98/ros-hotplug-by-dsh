from __future__ import annotations

from .base import LLMClient, LLMConfig, LLMError
from .deepseek import DeepSeekClient


def make_llm_client(config: LLMConfig) -> LLMClient:
    if config.provider == 'deepseek':
        return DeepSeekClient(config)
    raise LLMError(f'unsupported provider: {config.provider}')
