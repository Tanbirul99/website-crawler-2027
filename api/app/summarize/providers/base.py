"""The provider protocol and the errors the router acts on.

Error messages never contain keys or response bodies: they are logged and
may be shown to visitors as warnings.
"""

from typing import Literal, Protocol

from pydantic import BaseModel

# "map" calls read a few pages each; "reduce" writes the report (single-pass too).
Step = Literal["map", "reduce", "repair"]


class LLMProvider(Protocol):
    name: str
    context_tokens: int  # usable input budget for one call
    job_tokens: int  # page content sent over a whole job

    def model_for(self, step: Step) -> str: ...

    async def generate_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step = "reduce"
    ) -> T: ...


class ProviderError(Exception):
    """Base class. ``retry`` says whether the same provider may be tried again."""

    retry = False
    reason = "error"

    def __init__(self, provider: str, detail: str) -> None:
        super().__init__(f"{provider}: {detail}")
        self.provider = provider
        self.detail = detail


class QuotaError(ProviderError):
    """429: rate limit or daily quota. Skip the provider for the rest of the job."""

    reason = "rate limited or out of quota"


class AuthError(ProviderError):
    """401/403: missing, invalid or revoked key."""

    reason = "key rejected"


class RequestRejectedError(ProviderError):
    """Other 4xx, e.g. a schema the model does not accept or a request that is too large."""

    reason = "request rejected"


class RefusalError(ProviderError):
    """The model declined to answer (Claude ``stop_reason == "refusal"``, safety blocks)."""

    reason = "declined to answer"


class OverloadedError(ProviderError):
    """503/529 "high demand" or a timed-out call: move on to the next provider at once.

    Retrying the same overloaded model wastes the job's time budget.
    """

    reason = "overloaded"


class TransientError(ProviderError):
    """Other 5xx, 408/409 or a network error: worth a retry."""

    retry = True
    reason = "temporarily unavailable"


class BadOutputError(ProviderError):
    """The answer was cut off or did not match the schema."""

    retry = True
    reason = "returned an invalid answer"
