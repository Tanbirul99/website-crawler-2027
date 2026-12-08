"""Anthropic Claude over the Messages API (structured outputs). BYOK only (ADR-005).

Map calls use the fast model, the report itself the strong one.
"""

from typing import Any

import httpx
from pydantic import BaseModel

from app.config import LLMConfig
from app.summarize.providers.base import BadOutputError, RefusalError, Step
from app.summarize.providers.http import parse_output, post_json, strict_schema


class ClaudeProvider:
    def __init__(
        self, api_key: str, config: LLMConfig, client: httpx.AsyncClient, *, name: str = "claude"
    ) -> None:
        self.name = name
        self.context_tokens = config.claude_context_tokens
        self.job_tokens = config.claude_job_tokens
        self._key = api_key
        self._config = config
        self._client = client

    def model_for(self, step: Step) -> str:
        return self._config.claude_map_model if step == "map" else self._config.claude_reduce_model

    async def generate_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step = "reduce"
    ) -> T:
        config = self._config
        body: dict[str, Any] = {
            "model": self.model_for(step),
            "max_tokens": config.claude_max_output_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"format": {"type": "json_schema", "schema": strict_schema(schema)}},
        }
        data = await post_json(
            self._client,
            self.name,
            f"{config.claude_base_url}/messages",
            headers={"x-api-key": self._key, "anthropic-version": config.claude_api_version},
            body=body,
            timeout_s=config.timeout_s,
        )
        stop = data.get("stop_reason")
        if stop == "refusal":
            raise RefusalError(self.name, "declined to answer")
        if stop in ("max_tokens", "model_context_window_exceeded"):
            raise BadOutputError(self.name, "answer was cut off")
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        return parse_output(self.name, text, schema)
