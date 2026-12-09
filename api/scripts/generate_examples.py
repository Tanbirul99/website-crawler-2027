"""Regenerate every showcase example for the web gallery (P7.12, manual, real LLM calls).

    cd api; uv run python -m scripts.generate_examples

Review each report by hand afterwards; keep web/lib/examples.ts in sync.
"""

import asyncio
import sys

from scripts.make_example import main as make_example

# Varied site types; all public and crawl-friendly.
EXAMPLES = [
    ("fastapi", "https://fastapi.tiangolo.com/", "en", 10),  # docs
    ("brac", "https://www.brac.net/", "bn", 15),  # NGO, Bangla report
    ("plausible", "https://plausible.io/", "en", 15),  # SaaS with pricing
    ("simonwillison", "https://simonwillison.net/", "en", 12),  # blog
]


async def main() -> int:
    failed = []
    for slug, url, lang, pages in EXAMPLES:
        print(f"== {slug}", file=sys.stderr, flush=True)
        code = await make_example([slug, url, "--lang", lang, "--max-pages", str(pages)])
        if code:
            failed.append(slug)
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
