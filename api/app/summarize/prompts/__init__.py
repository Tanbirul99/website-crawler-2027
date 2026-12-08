"""Prompt templates. Bump PROMPT_VERSION whenever a template or rule changes."""

from functools import lru_cache
from pathlib import Path

PROMPT_VERSION = "2026-12-08.1"

LANGUAGE_RULES = {
    "en": "Write every text field in clear, simple English.",
    "bn": (
        "Write every text field (one_liner, claims, item names and descriptions, "
        "questions, answers, not_found) in natural, simple Bangla (বাংলা) using "
        "Bengali script, as a native speaker would write for a general reader. "
        "Keep product names, brand names, URLs, email addresses and code in their "
        "original form. Write numbers and prices as they appear on the site. "
        "Keep `site_type` and source ids exactly as specified (English)."
    ),
}

LENGTH_RULES = {
    "brief": (
        "Length: brief (about one page). One or two claims per section, at most "
        "5 offerings and 3 FAQ entries."
    ),
    "standard": (
        "Length: standard (about three pages). Two to four claims per section, "
        "up to 10 offerings and 5 FAQ entries."
    ),
    "extended": (
        "Length: extended (about five pages). Cover every section thoroughly: up "
        "to 6 claims per section, up to 15 offerings and 8 FAQ entries."
    ),
}


@lru_cache
def load(name: str) -> str:
    return (Path(__file__).parent / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, **values: str) -> str:
    """Fill ``{{key}}`` placeholders. Values are inserted once, never re-scanned."""
    template = load(name)
    out: list[str] = []
    rest = template
    while "{{" in rest:
        before, _, after = rest.partition("{{")
        key, sep, tail = after.partition("}}")
        out.append(before)
        if sep and key in values:
            out.append(values[key])
        else:
            out.append("{{" + key + sep)
        rest = tail if sep else ""
    out.append(rest)
    return "".join(out)


def system_prompt(language: str, tier: str) -> str:
    return render(
        "system", language_rules=LANGUAGE_RULES[language], length_rules=LENGTH_RULES[tier]
    )
