"""Provider chain for one job: BYOK → Gemini → Groq (ADR-005).

A provider that hits a quota, rejects the key or refuses is skipped for the
rest of the job; transient errors are retried with backoff first.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel

from app.summarize.providers.base import LLMProvider, ProviderError, Step

logger = logging.getLogger("app.summarize")


class Caller(Protocol):
    async def __call__[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step
    ) -> T: ...


class ChainExhaustedError(Exception):
    def __init__(self, failures: list[ProviderError]) -> None:
        names = ", ".join(f"{f.provider} ({f.reason})" for f in failures) or "none configured"
        super().__init__(f"No AI provider could write the report: {names}.")
        self.failures = failures


@dataclass
class Served:
    step: Step
    provider: str
    model: str


@dataclass
class ProviderRouter:
    providers: Sequence[LLMProvider]
    retries: int = 2
    backoff_s: float = 1.5
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    skipped: dict[str, str] = field(default_factory=dict)
    served: list[Served] = field(default_factory=list)

    async def run[R](
        self, work: Callable[[LLMProvider, Caller], Awaitable[R]]
    ) -> tuple[R, LLMProvider]:
        """Run ``work`` with the first provider that completes it."""
        failures: list[ProviderError] = []
        for provider in self.providers:
            if provider.name in self.skipped:
                continue
            try:
                return await work(provider, self._caller(provider)), provider
            except ProviderError as exc:
                self.skipped[provider.name] = exc.reason
                failures.append(exc)
                logger.warning(
                    "llm provider skipped",
                    extra={"provider": provider.name, "reason": exc.reason, "detail": exc.detail},
                )
        raise ChainExhaustedError(failures)

    def _caller(self, provider: LLMProvider) -> Caller:
        router = self

        class _Call:
            async def __call__[T: BaseModel](
                self, system: str, user: str, schema: type[T], *, step: Step
            ) -> T:
                return await router._call(provider, system, user, schema, step)

        return _Call()

    async def _call[T: BaseModel](
        self, provider: LLMProvider, system: str, user: str, schema: type[T], step: Step
    ) -> T:
        attempt = 0
        while True:
            try:
                result = await provider.generate_json(system, user, schema, step=step)
            except ProviderError as exc:
                if not exc.retry or attempt >= self.retries:
                    raise
                logger.info(
                    "llm call retried",
                    extra={"provider": provider.name, "step": step, "detail": exc.detail},
                )
                await self.sleep(self.backoff_s * 2**attempt)
                attempt += 1
                continue
            self.served.append(Served(step, provider.name, provider.model_for(step)))
            return result
