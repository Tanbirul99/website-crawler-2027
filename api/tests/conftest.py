import random
from collections.abc import Iterator

import pytest

from app.config import CrawlConfig, ExtractConfig, get_settings

PUBLIC_IP = "93.184.216.34"

VOCABULARY = (
    "solar pump farm water river field rice market price team service product "
    "customer support village district energy battery panel install repair loan "
    "season harvest school student teacher clinic doctor medicine road bridge bus "
    "train phone network signal shop bakery tea garden fish boat net storm rain "
    "cloud wind sun moon star book paper pen desk chair window door roof wall"
).split()


def prose(topic: str, n_words: int = 80) -> str:
    """Deterministic, topic-specific filler text (different topics are not duplicates)."""
    rng = random.Random(topic)
    return f"{topic}. " + " ".join(rng.choice(VOCABULARY) for _ in range(n_words))


def page(title: str, body: str = "", links: list[str] | None = None, head: str = "") -> str:
    anchors = "".join(links or [])
    return (
        f"<html><head><title>{title}</title>{head}</head>"
        f"<body><nav>{anchors}</nav><main><p>{body or prose(title)}</p></main>"
        f"<script>var tracking = 1;</script></body></html>"
    )


def link(href: str, rel: str | None = None) -> str:
    rel_attr = f' rel="{rel}"' if rel else ""
    return f'<a href="{href}"{rel_attr}>{href}</a>'


def make_resolver(table: dict[str, list[str]] | None = None):
    table = table or {}

    async def resolve(host: str, port: int) -> list[str]:
        if host in table:
            return table[host]
        if host.endswith(".example"):
            return [PUBLIC_IP]
        raise OSError("NXDOMAIN")

    return resolve


@pytest.fixture
def config() -> CrawlConfig:
    # Jina is off by default in tests; tests that need it enable it and mock r.jina.ai.
    return CrawlConfig(
        min_delay_s=0.0,
        max_crawl_delay_s=0.01,
        time_budget_s=10.0,
        extract=ExtractConfig(jina_enabled=False),
    )


@pytest.fixture
def resolver():
    return make_resolver()


@pytest.fixture(autouse=True)
def no_real_llm_keys(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never see real LLM keys, even if api/.env has them (CI calls no real LLM)."""
    monkeypatch.setenv("WC_LLM__GEMINI_API_KEY", "")
    monkeypatch.setenv("WC_LLM__GROQ_API_KEY", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # Settings cached at import time (e.g. app.main) may hold keys read from api/.env.
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
