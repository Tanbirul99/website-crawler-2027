"""Single-pass or batched map-reduce (ADR-006)."""

import asyncio
from collections.abc import Awaitable, Sequence
from typing import Literal

from app.config import LLMConfig
from app.summarize.budget import Source

Strategy = Literal["single_pass", "map_reduce"]


def choose(sources: Sequence[Source], context_tokens: int, config: LLMConfig) -> Strategy:
    total = sum(s.tokens for s in sources) + config.prompt_overhead_tokens
    return "single_pass" if total <= context_tokens else "map_reduce"


def batches(
    sources: Sequence[Source], context_tokens: int, config: LLMConfig
) -> list[list[Source]]:
    """Groups of up to ``batch_max_pages`` pages that each fit in one call."""
    room = context_tokens - config.prompt_overhead_tokens
    groups: list[list[Source]] = []
    current: list[Source] = []
    used = 0
    for source in sources:
        full = len(current) >= config.batch_max_pages or used + source.tokens > room
        if current and full:
            groups.append(current)
            current, used = [], 0
        current.append(source)
        used += source.tokens
    if current:
        # Fold a lone small tail into the previous batch when it still fits.
        if (
            groups
            and len(current) < config.batch_min_pages
            and len(groups[-1]) + len(current) <= config.batch_max_pages
            and sum(s.tokens for s in groups[-1]) + used <= room
        ):
            groups[-1].extend(current)
        else:
            groups.append(current)
    return groups


async def bounded_gather[T](calls: Sequence[Awaitable[T]], limit: int) -> list[T]:
    """Run awaitables with at most ``limit`` at a time; the first error cancels the rest."""
    semaphore = asyncio.Semaphore(max(limit, 1))

    async def guarded(call: Awaitable[T]) -> T:
        async with semaphore:
            return await call

    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(guarded(call)) for call in calls]
    except ExceptionGroup as errors:
        raise errors.exceptions[0] from None
    return [task.result() for task in tasks]
