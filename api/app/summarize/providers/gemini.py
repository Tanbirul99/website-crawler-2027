"""Google Gemini over REST (generateContent with a JSON schema). Server key or BYOK."""

from typing import Any

import httpx
from pydantic import BaseModel

from app.config import LLMConfig
from app.summarize.providers.base import BadOutputError, RefusalError, Step
from app.summarize.providers.http import parse_output, post_json, strict_schema

BLOCKED = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"}


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        config: LLMConfig,
        client: httpx.AsyncClient,
        *,
        name: str = "gemini",
        model: str | None = None,
    ) -> None:
        self.name = name
        self.model = model or config.gemini_model
        self.context_tokens = config.gemini_context_tokens
        self.job_tokens = config.gemini_job_tokens
        self._key = api_key
        self._config = config
        self._client = client

    def model_for(self, step: Step) -> str:
        return self.model

    async def generate_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step = "reduce"
    ) -> T:
        config = self._config
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": strict_schema(schema),
                "maxOutputTokens": config.gemini_max_output_tokens,
                "temperature": config.temperature,
            },
        }
        data = await post_json(
            self._client,
            self.name,
            f"{config.gemini_base_url}/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self._key},
            body=body,
            timeout_s=config.timeout_s,
        )
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise RefusalError(self.name, "prompt blocked")
        candidates = data.get("candidates") or []
        if not candidates:
            raise BadOutputError(self.name, "no answer")
        candidate = candidates[0]
        reason = candidate.get("finishReason", "STOP")
        if reason in BLOCKED:
            raise RefusalError(self.name, f"answer blocked ({reason.lower()})")
        if reason == "MAX_TOKENS":
            raise BadOutputError(self.name, "answer was cut off")
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return parse_output(self.name, text, schema)
