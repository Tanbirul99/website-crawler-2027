"""Command-line tools for running each pipeline stage on its own.

uv run python -m app.cli crawl https://example.com --max-pages 15 --max-depth 3
"""

import argparse
import asyncio
import sys
from collections import Counter

from app.config import get_settings
from app.crawler.engine import CrawlError, crawl
from app.crawler.models import CrawlProgress, CrawlResult


def _shorten(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def format_crawl(result: CrawlResult) -> str:
    lines = [f"Crawl of {result.start_url}", ""]
    header = f"{'#':>3}  {'score':>6}  {'d':>1}  {'words':>5}  {'title':<40}  url"
    lines += [header, "-" * len(header)]
    for page in sorted(result.pages, key=lambda p: p.rank):
        lines.append(
            f"{page.rank:>3}  {page.score:>6.3f}  {page.depth:>1}  {page.word_count:>5}  "
            f"{_shorten(page.title or '(no title)', 40):<40}  {page.final_url}"
        )

    if result.skipped:
        lines += ["", "Skipped:"]
        for reason, total in Counter(s.reason for s in result.skipped).most_common():
            lines.append(f"  {reason:<22} {total}")
    if result.warnings:
        lines += ["", "Warnings:"] + [f"  - {w}" for w in result.warnings]

    s = result.stats
    lines += [
        "",
        f"Accepted {s.pages_accepted} pages from {s.fetch_attempts} fetches in "
        f"{s.duration_ms / 1000:.1f}s (stopped: {s.stopped_reason}).",
        f"robots.txt: {s.robots}; sitemap URLs: {s.sitemap_urls}; links found: "
        f"{s.links_discovered} internal, {s.external_links} external; duplicates: {s.duplicates}.",
    ]
    return "\n".join(lines)


def _progress(progress: CrawlProgress) -> None:
    print(
        f"  [{progress.pages_done} pages, {progress.pages_queued} queued] {progress.current_url}",
        file=sys.stderr,
    )


async def _run_crawl(args: argparse.Namespace) -> int:
    settings = get_settings()
    try:
        result = await crawl(
            args.url,
            settings.crawl,
            max_pages=args.max_pages,
            max_depth=args.max_depth,
            on_progress=None if args.quiet else _progress,
        )
    except CrawlError as exc:
        print(f"error ({exc.code}): {exc.message}", file=sys.stderr)
        return 2
    print(format_crawl(result))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    crawl_cmd = commands.add_parser("crawl", help="Crawl a website and print the ranked pages.")
    crawl_cmd.add_argument("url")
    crawl_cmd.add_argument("--max-pages", type=int, default=None)
    crawl_cmd.add_argument("--max-depth", type=int, default=None)
    crawl_cmd.add_argument("--quiet", action="store_true", help="Do not print progress.")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Page titles contain any Unicode (™, Bangla, ...); Windows consoles default to cp1252.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.command == "crawl":
        return asyncio.run(_run_crawl(args))
    return 1  # pragma: no cover - argparse enforces the choices


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
