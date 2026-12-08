"""Manual report evaluation on real websites (P5.26). Never run in CI.

Needs real keys in api/.env (WC_LLM__GEMINI_API_KEY, WC_LLM__GROQ_API_KEY).

    cd api; uv run python -m scripts.eval_report
    cd api; uv run python -m scripts.eval_report --provider groq --lang bn https://brac.net/

Prints one line per site and writes docs/evals/<date>.md with the table and
every report rendered as Markdown.
"""

import argparse
import asyncio
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from app.cli import PROVIDER_CHOICES, make_report
from app.config import get_settings
from app.crawler.engine import CrawlError, crawl
from app.extract.kb import build_kb
from app.summarize.report import render_markdown

SITES = [
    "https://fastapi.tiangolo.com/",  # docs
    "https://www.python.org/",  # organization
    "https://www.brac.net/",  # NGO, Bangladesh
    "https://plausible.io/",  # SaaS with pricing
    "https://simonwillison.net/",  # blog
]
EVALS = Path(__file__).resolve().parents[2] / "docs" / "evals"


async def evaluate(url: str, args: argparse.Namespace) -> tuple[str, str]:
    settings = get_settings()
    started = time.perf_counter()
    try:
        result = await crawl(url, settings.crawl, max_pages=args.max_pages)
    except CrawlError as exc:
        return f"| {url} | crawl failed: {exc.code} | | | | | | |", ""
    kb = build_kb(result, settings.chunk)
    report, status, router = await make_report(
        kb, args.provider, language=args.lang, length_tier="auto"
    )
    elapsed = time.perf_counter() - started
    skipped = ", ".join(f"{k}: {v}" for k, v in router.skipped.items()) or "-"
    if report is None:
        return f"| {url} | no report: {status} | | | | | {elapsed:.0f} s | {skipped} |", ""
    meta = report.meta
    row = (
        f"| {url} | valid | {report.site_type} | {report.length_tier} | "
        f"{meta.citation_coverage:.0%} | {meta.provider}/{meta.strategy} | "
        f"{elapsed:.0f} s | {skipped} |"
    )
    return row, render_markdown(report)


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("urls", nargs="*", default=SITES)
    parser.add_argument("--provider", choices=PROVIDER_CHOICES, default="auto")
    parser.add_argument("--lang", choices=("en", "bn"), default="en")
    parser.add_argument("--max-pages", type=int, default=15)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args(argv)

    header = [
        "| Site | Schema | Type | Tier | Citations | Provider | Time | Fallbacks |",
        "|---|---|---|---|---|---|---|---|",
    ]
    rows: list[str] = []
    reports: list[str] = []
    for url in args.urls:
        row, rendered = await evaluate(url, args)
        print(row, flush=True)
        rows.append(row)
        if rendered:
            reports += [f"### {url}", "", rendered]
    if args.no_save:
        return 0
    today = datetime.now(UTC).date().isoformat()
    EVALS.mkdir(parents=True, exist_ok=True)
    path = EVALS / f"{today}-{args.provider}-{args.lang}.md"
    text = "\n".join(
        [f"# Report eval {today} ({args.provider}, {args.lang})", "", *header, *rows, "", *reports]
    )
    path.write_text(text, encoding="utf-8")
    print(f"saved {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(asyncio.run(main()))
