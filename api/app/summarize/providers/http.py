"""Helpers shared by the HTTP providers: strict JSON schemas, error mapping, parsing."""

import copy
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.summarize.providers.base import (
    AuthError,
    BadOutputError,
    OverloadedError,
    ProviderError,
    QuotaError,
    RequestRejectedError,
    TransientError,
)

DROP_KEYS = {"title", "default", "examples"}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The model's JSON schema in the subset Gemini, Groq (strict) and Claude all accept.

    References are inlined, every property is required, objects forbid extra
    properties, and titles/defaults/examples are removed.
    """
    raw = model.model_json_schema()
    defs = raw.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = defs[node["$ref"].rsplit("/", 1)[-1]]
            merged = {**copy.deepcopy(target), **{k: v for k, v in node.items() if k != "$ref"}}
            return walk(merged)
        out = {key: walk(value) for key, value in node.items() if key not in DROP_KEYS}
        if out.get("type") == "object" and "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    return walk(raw)


def error_for_status(provider: str, response: httpx.Response) -> ProviderError:
    status = response.status_code
    detail = f"HTTP {status}"
    if status == 429:
        return QuotaError(provider, detail)
    if status in (401, 403):
        return AuthError(provider, detail)
    if status in (503, 529):
        return OverloadedError(provider, detail)
    if status in (408, 409, 425) or status >= 500:
        return TransientError(provider, detail)
    return RequestRejectedError(provider, detail)


async def post_json(
    client: httpx.AsyncClient,
    provider: str,
    url: str,
    *,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout_s: float,
) -> dict[str, Any]:
    try:
        response = await client.post(url, headers=headers, json=body, timeout=timeout_s)
    except httpx.TimeoutException as exc:
        raise OverloadedError(provider, "timed out") from exc
    except httpx.TransportError as exc:
        raise TransientError(provider, "network error") from exc
    if response.status_code != 200:
        raise error_for_status(provider, response)
    try:
        data = response.json()
    except ValueError as exc:
        raise TransientError(provider, "response was not JSON") from exc
    if not isinstance(data, dict):
        raise TransientError(provider, "unexpected response shape")
    return data


def parse_output[T: BaseModel](provider: str, text: str | None, schema: type[T]) -> T:
    if not text:
        raise BadOutputError(provider, "empty answer")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    try:
        return schema.model_validate_json(cleaned)
    except ValidationError as exc:
        raise BadOutputError(provider, "answer did not match the schema") from exc
