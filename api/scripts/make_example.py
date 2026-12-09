"""Save a full job result (KB + report) as a web example (manual, real LLM calls).

    cd api; uv run python -m scripts.make_example fastapi https://fastapi.tiangolo.com/
    cd api; uv run python -m scripts.make_example brac https://www.brac.net/ --lang bn

Writes web/public/examples/<slug>.json in the JobResult shape the API returns.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from app.cli import PROVIDER_CHOICES, make_report
from app.config import get_settings
from app.crawler.engine import crawl
from app.extract.kb import build_kb
from app.models import JobResult

OUT = Path(__file__).resolve().parents[2] / "web" / "public" / "examples"


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slug")
    parser.add_argument("url")
    parser.add_argument("--lang", choices=("en", "bn"), default="en")
    parser.add_argument("--provider", choices=PROVIDER_CHOICES, default="auto")
    parser.add_argument("--max-pages", type=int, default=15)
    args = parser.parse_args(argv)

    settings = get_settings()
    kb = build_kb(await crawl(args.url, settings.crawl, max_pages=args.max_pages), settings.chunk)
    report, status, _ = await make_report(kb, args.provider, language=args.lang, length_tier="auto")
    print(status, file=sys.stderr)
    if report is None:
        return 3
    result = JobResult(
        job_id=f"example-{args.slug}",
        state="completed",
        kb=kb,
        report=report,
    )
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{args.slug}.json"
    path.write_text(result.model_dump_json(), encoding="utf-8")
    print(f"saved {path} ({path.stat().st_size // 1024} KB)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
