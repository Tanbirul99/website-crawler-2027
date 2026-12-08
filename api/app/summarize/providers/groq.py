"""Groq over its OpenAI-compatible REST API (strict json_schema output). Server key or BYOK."""

from typing import Any

import httpx
from pydantic import BaseModel

from app.config import LLMConfig
from app.summarize.providers.base import BadOutputError, RefusalError, Step
from app.summarize.providers.http import parse_output, post_json, strict_schema


class GroqProvider:
    def __init__(
        self, api_key: str, config: LLMConfig, client: httpx.AsyncClient, *, name: str = "groq"
    ) -> None:
        self.name = name
        self.context_tokens = config.groq_context_tokens
        self.job_tokens = config.groq_job_tokens
        self._key = api_key
        self._config = config
        self._client = client

    def model_for(self, step: Step) -> str:
        return self._config.groq_model

    async def generate_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step = "reduce"
    ) -> T:
        config = self._config
        body: dict[str, Any] = {
            "model": config.groq_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": True,
                    "schema": strict_schema(schema),
                },
            },
            "max_completion_tokens": config.groq_max_output_tokens,
            "temperature": config.temperature,
        }
        if config.groq_reasoning_effort:
            body["reasoning_effort"] = config.groq_reasoning_effort
        data = await post_json(
            self._client,
            self.name,
            f"{config.groq_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._key}"},
            body=body,
            timeout_s=config.timeout_s,
        )
        choices = data.get("choices") or []
        if not choices:
            raise BadOutputError(self.name, "no answer")
        choice = choices[0]
        reason = choice.get("finish_reason")
        if reason == "length":
            raise BadOutputError(self.name, "answer was cut off")
        if reason == "content_filter":
            raise RefusalError(self.name, "answer blocked")
        message = choice.get("message") or {}
        return parse_output(self.name, message.get("content"), schema)
