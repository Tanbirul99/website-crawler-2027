"""Command-line tools for running each pipeline stage on its own.

uv run python -m app.cli crawl https://example.com --max-pages 15 --max-depth 3
uv run python -m app.cli kb https://example.com --out out/example
uv run python -m app.cli export-openapi [--check]
"""

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

from app.config import CrawlConfig, LLMConfig, get_settings
from app.crawler.engine import CrawlError, crawl
from app.crawler.models import CrawlProgress, CrawlResult
from app.extract.kb import build_kb, kb_files
from app.models import DeveloperKB, Report
from app.summarize.factory import ByokKey, build_providers
from app.summarize.providers.base import LLMProvider
from app.summarize.providers.fake import FakeProvider
from app.summarize.report import render_markdown, write_report
from app.summarize.router import ChainExhaustedError, ProviderRouter

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "web" / "lib" / "openapi.json"
KB_TOP_FILES = ("llms.txt", "llms-full.txt", "chunks.jsonl", "manifest.json", "sitemap-tree.json")


def _shorten(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


def format_crawl(result: CrawlResult) -> str:
    lines = [f"Crawl of {result.start_url}", ""]
    header = f"{'#':>3}  {'score':>6}  {'d':>1}  {'words':>5}  {'via':<11}  {'title':<40}  url"
    lines += [header, "-" * len(header)]
    for page in sorted(result.pages, key=lambda p: p.rank):
        lines.append(
            f"{page.rank:>3}  {page.score:>6.3f}  {page.depth:>1}  {page.word_count:>5}  "
            f"{page.extraction:<11}  {_shorten(page.title or '(no title)', 40):<40}  "
            f"{page.final_url}"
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
        f"JavaScript-only pages: {s.js_shells} (Jina Reader calls: {s.jina_calls}).",
    ]
    return "\n".join(lines)


def format_kb(kb: DeveloperKB, out: Path) -> str:
    methods = Counter(p.extraction for p in kb.pages)
    sizes = [c.tokens for c in kb.chunks]
    lines = [
        f"Knowledge base for {kb.site.title} ({kb.site.host}) written to {out}",
        f"  pages:  {len(kb.pages)} ({', '.join(f'{m} {n}' for m, n in methods.most_common())})",
        f"  words:  {sum(p.word_count for p in kb.pages)}",
    ]
    if sizes:
        lines.append(
            f"  chunks: {len(sizes)} (tokens min {min(sizes)}, "
            f"avg {sum(sizes) // len(sizes)}, max {max(sizes)})"
        )
    else:
        lines.append("  chunks: 0")
    lines.append(f"  files:  {', '.join(KB_TOP_FILES)}, pages/*.md")
    return "\n".join(lines)


def write_kb(kb: DeveloperKB, out: Path) -> None:
    """Write the KB files; replaces only files this tool owns (top files and pages/*.md)."""
    pages_dir = out / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    for stale in pages_dir.glob("*.md"):
        stale.unlink()
    for name, content in kb_files(kb).items():
        (out / name).write_text(content, encoding="utf-8", newline="\n")


def _progress(progress: CrawlProgress) -> None:
    print(
        f"  [{progress.pages_done} pages, {progress.pages_queued} queued] {progress.current_url}",
        file=sys.stderr,
    )


async def _crawl_or_report(args: argparse.Namespace, config: CrawlConfig) -> CrawlResult | None:
    try:
        return await crawl(
            args.url,
            config,
            max_pages=args.max_pages,
            max_depth=args.max_depth,
            on_progress=None if args.quiet else _progress,
        )
    except CrawlError as exc:
        print(f"error ({exc.code}): {exc.message}", file=sys.stderr)
        return None


def _crawl_config(args: argparse.Namespace) -> CrawlConfig:
    config = get_settings().crawl
    if getattr(args, "no_jina", False):
        config = config.model_copy(
            update={"extract": config.extract.model_copy(update={"jina_enabled": False})}
        )
    return config


async def _run_crawl(args: argparse.Namespace) -> int:
    result = await _crawl_or_report(args, _crawl_config(args))
    if result is None:
        return 2
    print(format_crawl(result))
    return 0


async def _run_kb(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if out.exists() and any(out.iterdir()) and not args.force:
        print(
            f"error: {out} is not empty; choose another folder or pass --force "
            "(replaces the KB files and pages/*.md there).",
            file=sys.stderr,
        )
        return 2
    result = await _crawl_or_report(args, _crawl_config(args))
    if result is None:
        return 2
    kb = build_kb(result, get_settings().chunk)
    write_kb(kb, out)
    if not args.quiet:
        print(format_crawl(result), end="\n\n")
    print(format_kb(kb, out))
    return 0


PROVIDER_CHOICES = ("auto", "fake", "gemini", "groq", "claude")


def chain_for(choice: str, config: LLMConfig, client: httpx.AsyncClient) -> list[LLMProvider]:
    """auto: the server chain from env keys; one name: only that provider.

    Claude is BYOK only, so the CLI reads its key from ANTHROPIC_API_KEY.
    """
    if choice == "fake":
        return [FakeProvider()]
    if choice == "claude":
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        byok_only = config.model_copy(update={"gemini_api_key": None, "groq_api_key": None})
        return build_providers(byok_only, client, ByokKey("claude", key)) if key else []
    chain = build_providers(config, client)
    return chain if choice == "auto" else [p for p in chain if p.name.startswith(choice)]


async def make_report(
    kb: DeveloperKB, choice: str, *, language: str, length_tier: str
) -> tuple[Report | None, str, ProviderRouter]:
    """Write the report for a KB; returns (report or None, a status line, the router)."""
    config = get_settings().llm
    async with httpx.AsyncClient() as client:
        chain = chain_for(choice, config, client)
        router = ProviderRouter(chain, retries=config.retries, backoff_s=config.backoff_s)
        if not chain:
            return None, f"no provider available for '{choice}' (set its API key)", router
        started = time.perf_counter()
        try:
            report = await write_report(
                kb, router, config, language=language, length_tier=length_tier
            )
        except ChainExhaustedError as exc:
            return None, str(exc), router
    elapsed = time.perf_counter() - started
    meta = report.meta
    status = (
        f"report: {meta.provider}/{meta.model}, {meta.strategy}, {report.length_tier}, "
        f"{meta.pages_used} pages, coverage {meta.citation_coverage:.0%}, {elapsed:.1f} s"
    )
    return report, status, router


async def _run_report(args: argparse.Namespace) -> int:
    result = await _crawl_or_report(args, _crawl_config(args))
    if result is None:
        return 2
    kb = build_kb(result, get_settings().chunk)
    report, status, router = await make_report(
        kb, args.provider, language=args.lang, length_tier=args.length
    )
    for name, reason in router.skipped.items():
        print(f"skipped {name}: {reason}", file=sys.stderr)
    if report is None:
        print(f"error: {status}", file=sys.stderr)
        return 3
    if args.json:
        Path(args.json).write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(render_markdown(report))
    print(status, file=sys.stderr)
    return 0


def openapi_text() -> str:
    from app.main import create_app

    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


def _run_export_openapi(args: argparse.Namespace) -> int:
    """Write the OpenAPI schema for the web app's generated types (ADR-008)."""
    out = Path(args.out)
    text = openapi_text()
    if args.check:
        current = out.read_text(encoding="utf-8") if out.exists() else ""
        if current != text:
            print(
                f"error: {out} is out of date; run `uv run python -m app.cli export-openapi`.",
                file=sys.stderr,
            )
            return 1
        print(f"{out} is up to date.")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    crawl_cmd = commands.add_parser("crawl", help="Crawl a website and print the ranked pages.")
    crawl_cmd.add_argument("url")
    crawl_cmd.add_argument("--max-pages", type=int, default=None)
    crawl_cmd.add_argument("--max-depth", type=int, default=None)
    crawl_cmd.add_argument("--quiet", action="store_true", help="Do not print progress.")
    crawl_cmd.add_argument("--no-jina", action="store_true", help="Never call Jina Reader.")

    kb_cmd = commands.add_parser(
        "kb", help="Crawl a website and write its Developer Knowledge Base to a folder."
    )
    kb_cmd.add_argument("url")
    kb_cmd.add_argument("--out", required=True, help="Output folder (created if missing).")
    kb_cmd.add_argument("--force", action="store_true", help="Write into a non-empty folder.")
    kb_cmd.add_argument("--max-pages", type=int, default=None)
    kb_cmd.add_argument("--max-depth", type=int, default=None)
    kb_cmd.add_argument("--quiet", action="store_true", help="Print only the summary.")
    kb_cmd.add_argument("--no-jina", action="store_true", help="Never call Jina Reader.")

    report_cmd = commands.add_parser(
        "report", help="Crawl a website and print its plain-language report (calls an LLM)."
    )
    report_cmd.add_argument("url")
    report_cmd.add_argument("--lang", choices=("en", "bn"), default="en")
    report_cmd.add_argument(
        "--provider",
        choices=PROVIDER_CHOICES,
        default="auto",
        help="auto = Gemini then Groq from the WC_LLM__* keys; claude reads ANTHROPIC_API_KEY.",
    )
    report_cmd.add_argument(
        "--length", choices=("auto", "brief", "standard", "extended"), default="auto"
    )
    report_cmd.add_argument("--json", help="Also save the report as JSON to this file.")
    report_cmd.add_argument("--max-pages", type=int, default=None)
    report_cmd.add_argument("--max-depth", type=int, default=None)
    report_cmd.add_argument("--quiet", action="store_true", help="Do not print progress.")
    report_cmd.add_argument("--no-jina", action="store_true", help="Never call Jina Reader.")

    openapi_cmd = commands.add_parser(
        "export-openapi", help="Write the API's OpenAPI schema to web/lib/openapi.json."
    )
    openapi_cmd.add_argument("--out", default=str(OPENAPI_PATH))
    openapi_cmd.add_argument(
        "--check", action="store_true", help="Fail if the file differs instead of writing it."
    )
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
    if args.command == "kb":
        return asyncio.run(_run_kb(args))
    if args.command == "report":
        return asyncio.run(_run_report(args))
    if args.command == "export-openapi":
        return _run_export_openapi(args)
    return 1  # pragma: no cover - argparse enforces the choices


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
