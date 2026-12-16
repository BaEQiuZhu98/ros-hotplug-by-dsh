from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import time

import requests

from .base import LLMClient, LLMConfig, LLMError, LLMParseError, LLMTimeoutError

_LOGGER = logging.getLogger(__name__)


class DeepSeekClient(LLMClient):

    def __init__(self, config: LLMConfig) -> None:
        if config.provider != 'deepseek':
            raise LLMError(f'DeepSeekClient not suppott provider : {config.provider}')
        if not config.api_key:
            raise LLMError('api_key is null')
        self.cfg = config
        self.last_metadata = {}
        self._last_response_metadata = {}
        self._endpoint = f'{config.base_url}/chat/completions'
        self._session = requests.Session()
        self._session.headers.update({
            'Authorization': f'Bearer {config.api_key}',
            'Content-Type': 'application/json',
        })

    def plan(self, messages: list[dict], schema: dict) -> dict:
        request_time = datetime.now(timezone.utc).isoformat()
        started = time.monotonic()
        self._last_response_metadata = {}
        body = {
            'model': self.cfg.model,
            'messages': self._inject_schema(messages, schema),
            'temperature': self.cfg.temperature,
            'response_format': {'type': 'json_object'},
            'max_tokens': self.cfg.max_tokens
        }
        content = self._post_with_retry(body)
        response_meta = self._last_response_metadata or {}
        usage = response_meta.get('usage') or {}
        self.last_metadata = {
            'model': response_meta.get('model') or self.cfg.model,
            'response_id': response_meta.get('response_id'),
            'request_time': request_time,
            'latency_ms': round((time.monotonic() - started) * 1000.0, 3),
            'prompt_tokens': usage.get('prompt_tokens'),
            'completion_tokens': usage.get('completion_tokens'),
            'total_tokens': usage.get('total_tokens'),
            'finish_reason': response_meta.get('finish_reason'),
            'temperature': self.cfg.temperature,
        }
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMParseError(
                f'reponse is invalid json format: {exc}', raw_content=content
            ) from exc
        if not isinstance(data, dict):
            raise LLMParseError(
                f'invalid type of {type(data).__name__}', raw_content=content
            )
        return data

    @staticmethod
    def _inject_schema(message: list[dict], schema: dict) -> list[dict]:
        schema_text = json.dumps(schema, ensure_ascii=False, indent=2)
        instruction = (
            '请严格按下面的 JSON Schema 输出，只返回 json，不要任何额外解释：\n'
            f'{schema_text}'
        )
        out = [dict(m) for m in message]
        for msg in out:
            if msg.get('role') == 'system':
                msg['content'] = f"{msg.get('content', '')}\n\n{instruction}"
                break
        else:
            out.insert(0, {'role': 'system', 'content': instruction})
        return out

    def _post_with_retry(self, body: dict) -> str:
        attempts = self.cfg.max_retries + 1
        last_exc: Exception | None = None

        for i in range(attempts):
            try:
                resp = self._session.post(self._endpoint, json=body, timeout=self.cfg.timeout_sec)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                _LOGGER.warning(
                    f'request is fail, times/all:{i+1}/{attempts}: {exc}'
                )
            else:
                if resp.status_code == 429:
                    _LOGGER.warning(
                        f'request is fail, times/all:{i+1}/{attempts}'
                    )
                elif 400 <= resp.status_code < 500:
                    raise LLMError(f'HTTP {resp.status_code} : {resp.text}')
                elif resp.status_code >= 500:
                    last_exc = LLMTimeoutError(f'HTTP {resp.status_code}', attempts=i+1)
                else:
                    return self._extract_content(resp)

            time.sleep(0.5 * (2 ** i))
        raise LLMTimeoutError(
            f'retry all time is fail, err: {last_exc}', attempts=attempts
        )

    def _extract_content(self, resp: requests.Response) -> str:
        try:
            payload = resp.json()
            choice = (payload.get('choices') or [{}])[0] or {}
            message = choice.get('message') or {}
            self._last_response_metadata = {
                'response_id': payload.get('id'),
                'model': payload.get('model'),
                'usage': payload.get('usage') or {},
                'finish_reason': choice.get('finish_reason'),
            }
            return message['content']
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMParseError(
                f'invalid response : {exc}, body : {resp.text}'
            ) from exc
