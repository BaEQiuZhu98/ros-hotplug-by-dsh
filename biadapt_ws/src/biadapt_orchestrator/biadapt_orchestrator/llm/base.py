from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping

class LLMError(Exception):
    pass

class LLMTimeoutError(LLMError):
    def __init__(self, message: str, *, attempts: int = 0) -> None:
        super().__init__(message)
        self.attempts = attempts


class LLMParseError(LLMError):
    def __init__(self, message: str, *, raw_content: str = '') -> None:
        super().__init__(message)
        self.raw_content = raw_content

@dataclass(frozen=True)
class LLMConfig:
    provider: str = 'deepseek'
    model: str = 'deepseek-chat'
    base_url: str = 'https://api.deepseek.com'
    temperature: float = 0.1
    timeout_sec: float = 30.0
    max_retries: int = 2
    max_tokens: int = 2048
    api_key_env: str = 'DEEPSEEK_API_KEY'
    api_key: str = field(default='', repr=False)

    @classmethod
    def from_dict(cls, cfg: Mapping[str, Any], env: Mapping[str, str]) -> 'LLMConfig':
        provider = str(cfg.get('provider', 'deepseek'))
        api_key_env = str(cfg.get('api_key_env', 'DEEPSEEK_API_KEY'))
        api_key = env.get(api_key_env, '')
        if not api_key:
            raise LLMError(
                f'api_key_env {api_key_env} is not set')

        return cls(
            provider=provider,
            model=str(cfg.get('model', 'deepseek-chat')),
            base_url=str(cfg.get('base_url', 'https://api.deepseek.com')).rstrip('/'),
            temperature=float(cfg.get('temperature', 0.1)),
            timeout_sec=float(cfg.get('timeout_sec', 30.0)),
            max_retries=int(cfg.get('max_retries', 2)),
            max_tokens=int(cfg.get('max_tokens', 2048)),
            api_key_env=api_key_env,
            api_key=api_key,
        )

class LLMClient(ABC):
    @abstractmethod
    def plan(self, messages: list[dict], schema: dict) -> dict:
        """
        Args:
            messages: [{'role': 'system'|'user'|'assistant', 'content': str}]
            schema: JSON Schema，用于在提示词里描述输出格式

        Returns:
            解析后的 dict

        Raises:
            LLMError: 配置错误、HTTP 4xx 等不可重试的失败
            LLMTimeoutError: 网络超时/连接失败，重试耗尽
            LLMParseError: 响应不是合法 JSON
        """