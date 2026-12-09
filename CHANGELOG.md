# Changelog

All notable changes, newest first. Versions follow the project phases.

## v0.6.0 (2026-12-09): Web experience
- Landing page, job progress page, report view with citation hover cards and
  Save as PDF, Developer KB view with ZIP/JSON download, examples gallery,
  dark mode, Bangla font.
- Overloaded or slow AI providers are skipped at once.

## v0.5.0 (2026-12-08): AI report engine
- Plain-language report in English or Bangla with source citations.
- Provider chain on free tiers (Gemini, Gemini fallback, Groq) plus BYOK
  (Claude, Gemini, Groq); budgets, single-pass or map-reduce, citation repair.
- `report` CLI command and manual eval script.

## v0.4.0 (2026-12-08): Job API
- Asynchronous jobs with progress, per-IP daily limits, uniform errors,
  JSON logs with keys redacted, OpenAPI export.

## v0.3.0 (2026-12-08): Extraction and Developer KB
- Clean Markdown per page, Jina Reader fallback for JavaScript pages,
  `llms.txt`, `llms-full.txt`, chunks, manifest, site tree, `kb` CLI.

## v0.2.0 (2026-12-08): Crawler engine
- robots.txt, sitemaps, SSRF guard, prioritized frontier, rate limiting,
  near-duplicate detection, `crawl` CLI.

## v0.1.0 (2026-12-08): Foundation
- FastAPI and Next.js skeletons, CI, health check, project docs.
