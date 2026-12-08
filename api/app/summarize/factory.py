"""Build the provider chain for one job: BYOK first, then the server's Gemini and Groq keys."""

from dataclasses import dataclass, field

import httpx

from app.config import LLMConfig
from app.summarize.providers.base import LLMProvider
from app.summarize.providers.claude import ClaudeProvider
from app.summarize.providers.gemini import GeminiProvider
from app.summarize.providers.groq import GroqProvider

PROVIDER_CLASSES = {"claude": ClaudeProvider, "gemini": GeminiProvider, "groq": GroqProvider}


@dataclass
class ByokKey:
    """A visitor's own key. Never logged (``repr`` hides it); dropped after the job."""

    provider: str
    key: str = field(repr=False)


def build_providers(
    config: LLMConfig, client: httpx.AsyncClient, byok: ByokKey | None = None
) -> list[LLMProvider]:
    chain: list[LLMProvider] = []
    if byok is not None:
        cls = PROVIDER_CLASSES[byok.provider]
        chain.append(cls(byok.key, config, client, name=byok.provider))
    taken = {p.name for p in chain}
    if config.gemini_api_key is not None:
        key = config.gemini_api_key.get_secret_value()
        name = "gemini-server" if "gemini" in taken else "gemini"
        chain.append(GeminiProvider(key, config, client, name=name))
        if config.gemini_fallback_model:
            chain.append(
                GeminiProvider(
                    key, config, client, name=f"{name}-fallback", model=config.gemini_fallback_model
                )
            )
    if config.groq_api_key is not None:
        name = "groq-server" if "groq" in taken else "groq"
        chain.append(
            GroqProvider(config.groq_api_key.get_secret_value(), config, client, name=name)
        )
    return chain
