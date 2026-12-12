from __future__ import annotations

import json
import logging
import time

import requests

from .base import LLMClient, LLMConfig, LLMError, LLMParseError, LLMTimeoutError

_LOGGER = logging.getLogger(__name__)

class DeepSeekClient(LLMClient):
    def __init__(self, config : LLMConfig) -> None:
        if config.provider != 'deepseek':
            raise LLMError(f'DeepSeekClient not suppott provider : {config.provider}')
        if not config.api_key:
            raise LLMError('api_key is null')
        self.cfg = config
        self._endpoint = f'{config.base_url}/chat/completions'
        self._session = requests.Session()
        self._session.headers.update({
            'Authorization': f'Bearer {config.api_key}',
            'Content-Type': 'application/json',
        })

    def plan(self, messages: list[dict], schema: dict) -> dict:
        body = {
            'model' : self.cfg.model,
            'messages' : self._inject_schema(messages, schema),
            'temperature': self.cfg.temperature,
            'response_format': {'type': 'json_object'},
            'max_tokens': self.cfg.max_tokens
        }
        content = self._post_with_retry(body)
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMParseError(f"reponse is invalid json format: {exc}", raw_content=content) from exc
        if not isinstance(data, dict):
            raise LLMParseError(f"invalid type of {type(data).__name__}", raw_content=content)
        return data

    @staticmethod
    def _inject_schema(message : list[dict], schema : dict) -> list[dict]:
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
            out.insert(0, {'role' : 'system', 'content' : instruction})
        return out

    def _post_with_retry(self, body : dict) -> str:
        attempts = self.cfg.max_retries + 1
        last_exc : Exception | None = None

        for i in range(attempts):
            try:
                resp = self._session.post(self._endpoint, json=body, timeout=self.cfg.timeout_sec)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                _LOGGER.warning(f"request is fail, times/all:{i+1}/{attempts}", exc)
            else:
                if resp.status_code == 429:
                    _LOGGER.warning(f"request is fail, times/all:{i+1}/{attempts}", exc)
                elif 400 <= resp.status_code < 500:
                    raise LLMError(f"HTTP {resp.status_code} : {resp.text}")
                elif resp.status_code >= 500:
                    last_exc = LLMTimeoutError(f"HTTP {resp.status_code}", attempts=i+1)
                else:
                    return self._extract_content(resp)

            time.sleep(0.5 * (2 ** i))
        raise LLMTimeoutError(f"retry all time is fail, err: {last_exc}", attempts=attempts)

    @staticmethod
    def _extract_content(resp : requests.Response) -> str:
        try:
            payload = resp.json()
            return payload['choices'][0]['message']['content']
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMParseError(f"invalid response : {exc}, body : {resp.text}") from exc