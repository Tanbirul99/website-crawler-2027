# Master checklist

Stable IDs (`P<phase>.<nn>`) are used in commits, PRs and `PROGRESS.md`.
Tick an item only when its code, tests and docs are done (see the Definition
of Done in `WORKFLOW.md`). Never renumber; add new items at the end of a
section with the next free number. Deferred items: `- [~] ... (deferred: why)`.

Legend: `[ ]` todo · `[x]` done · `[~]` deferred

## P0 Planning (this session)
- [x] P0.01 Project idea analyzed, constraints fixed ($0, low infra complexity)
- [x] P0.02 Architecture documented (`ARCHITECTURE.md`)
- [x] P0.03 Initial ADRs recorded (`DECISIONS.md`, ADR-001..010)
- [x] P0.04 7-phase roadmap (`ROADMAP.md`)
- [x] P0.05 Master checklist (this file)
- [x] P0.06 Workflow and memory system (`WORKFLOW.md`, `PROGRESS.md`, `CLAUDE.md`)
- [x] P0.07 User reviewed and approved the plan

## P1 Foundation and walking skeleton
- [x] P1.01 `git init`, `.gitignore`, `.gitattributes`, `.editorconfig`
- [x] P1.02 MIT `LICENSE`, README stub
- [x] P1.03 `api/` created with uv, Python 3.13 pinned
- [x] P1.04 FastAPI app factory + `config.py` (pydantic-settings)
- [x] P1.05 `GET /health` returns `{status, version}`
- [x] P1.06 CORS configured from settings
- [x] P1.07 `api/.env.example` with placeholders
- [x] P1.08 ruff configured (lint + format), passes
- [x] P1.09 pytest + pytest-asyncio + coverage; `/health` test passes
- [x] P1.10 `web/` created: Next.js App Router, TypeScript, ESLint, Tailwind
- [x] P1.11 shadcn/ui initialized
- [x] P1.12 Placeholder landing page showing API status
- [x] P1.13 Prettier + `typecheck` script
- [x] P1.14 Vitest + Testing Library with one passing test
- [x] P1.15 `web/.env.example` with `NEXT_PUBLIC_API_URL`
- [x] P1.16 GitHub Actions CI: `api` job (sync, ruff, pytest)
- [x] P1.17 GitHub Actions CI: `web` job (ci, lint, typecheck, test, build)
- [x] P1.18 Public GitHub repo created and pushed
- [x] P1.19 `main` protected, CI required
- [x] P1.20 Render free web service deployed from `api/` (done in Phase 7)
- [x] P1.21 Vercel project deployed from `web/` (done in Phase 7)
- [x] P1.22 Live page shows "API online"; URLs recorded in PROGRESS.md (done in Phase 7)
- [x] P1.23 Secret scan of history clean
- [x] P1.24 PR merged, tag `v0.1.0`

## P2 Crawler engine
- [x] P2.01 SSRF: scheme and port allow-list
- [x] P2.02 SSRF: DNS resolution + blocked IPv4/IPv6 ranges (incl. metadata IP)
- [x] P2.03 SSRF: reject IP-literal hosts and URL credentials
- [x] P2.04 SSRF: redirect re-validation helper
- [x] P2.05 SSRF test suite (all cases in ROADMAP P2 criteria)
- [x] P2.06 URL normalization (all rules in ARCHITECTURE §4.1)
- [x] P2.07 Scope check (same host, `www` equivalence)
- [x] P2.08 Skip rules (extensions, low-value paths, schemes)
- [x] P2.09 Normalization + scope + skip unit tests
- [x] P2.10 robots.txt fetch + protego evaluation for our UA
- [x] P2.11 `Crawl-delay` support (capped at 2 s)
- [x] P2.12 Sitemap discovery (robots `Sitemap:` + `/sitemap.xml`)
- [x] P2.13 Sitemap + sitemap-index parsing, gzip, 500-URL cap
- [x] P2.14 Frontier: max-heap, visited set, depth tracking
- [x] P2.15 Scoring formula with config weights
- [x] P2.16 Lazy re-scoring on new inlinks
- [x] P2.17 Frontier/scoring unit tests with hand-built URL sets
- [x] P2.18 Fetcher: shared httpx client, timeouts, User-Agent
- [x] P2.19 Fetcher: streamed body with 2 MB cap
- [x] P2.20 Fetcher: content-type filter (HTML only)
- [x] P2.21 Fetcher: manual redirects (≤5), SSRF + scope check each hop
- [x] P2.22 Fetcher: per-host politeness delay
- [x] P2.23 Dedupe: SHA-256 exact
- [x] P2.24 Dedupe: 64-bit SimHash + Hamming ≤ 3
- [x] P2.25 Dedupe unit tests
- [x] P2.26 Engine: async worker pool (concurrency 4)
- [x] P2.27 Engine: page, depth, wall-clock limits
- [x] P2.28 Engine: link extraction with selectolax (`<base>` aware)
- [x] P2.29 Engine: progress callback + `CrawlResult` (pages, skips, stats)
- [x] P2.30 `cli crawl` command with ranked output table
- [x] P2.31 Mocked mini-site integration test (~15 pages, traps included)
- [x] P2.32 Coverage ≥ 85% for `crawler/` and `security/`
- [x] P2.33 Manual crawl of 3 real sites, notes in PROGRESS.md
- [x] P2.34 ADRs for any deviations; PR merged, tag `v0.2.0`

## P3 Extraction and Developer KB
- [x] P3.01 trafilatura → Markdown (tables, links, headings kept)
- [x] P3.02 Metadata extraction (title, description, lang, canonical, dates, og, word count)
- [x] P3.03 Fallback when trafilatura returns nothing
- [x] P3.04 JS-shell detection heuristic
- [x] P3.05 Jina Reader client (per-job cap, timeout)
- [x] P3.06 Extraction wired into crawl loop; dedupe on extracted text
- [x] P3.07 Heading-aware chunker (token estimate, overlap, `heading_path`)
- [x] P3.08 Chunker avoids splitting code blocks and tables
- [x] P3.09 `pages/*.md` with YAML front matter, stable slugs
- [x] P3.10 `llms.txt` generator
- [x] P3.11 `llms-full.txt` generator
- [x] P3.12 `chunks.jsonl` generator
- [x] P3.13 `manifest.json` (site info, pages, stats, generator version)
- [x] P3.14 `sitemap-tree.json` (path hierarchy)
- [x] P3.15 Pydantic models: `ExtractedPage`, `Chunk`, `DeveloperKB`
- [x] P3.16 `cli kb <url> --out <dir>`
- [x] P3.17 Saved HTML fixtures (blog, docs, landing, pricing table, SPA shell)
- [x] P3.18 Golden-file extraction tests
- [x] P3.19 JS-detect + Jina path tests (mocked)
- [x] P3.20 Chunker property tests (size bounds, no empty, overlap)
- [x] P3.21 `llms.txt` format test
- [x] P3.22 Manual KB review on 3 real sites, notes in PROGRESS.md
- [x] P3.23 PR merged, tag `v0.3.0`

## P4 Job API and pipeline
- [x] P4.01 Models: `JobRequest`, `JobStatus`, `JobResult`, `ErrorResponse` (+ Swagger examples)
- [x] P4.02 Request validation (URL format, limits)
- [x] P4.03 `JobStore`: in-memory, TTL 60 min, 50-job cap, asyncio-safe
- [x] P4.04 Pipeline state machine incl. `completed_partial`
- [x] P4.05 Progress updates + per-stage timings + warnings
- [x] P4.06 Global job wall-clock budget
- [x] P4.07 Concurrency cap (2 jobs, `server_busy`)
- [x] P4.08 `POST /api/jobs`
- [x] P4.09 `GET /api/jobs/{id}`
- [x] P4.10 `GET /api/jobs/{id}/result`
- [x] P4.11 `GET /api/limits`
- [x] P4.12 Per-IP daily rate limiter (server-key and BYOK buckets), `Retry-After`
- [x] P4.13 Client IP from first `X-Forwarded-For` hop
- [x] P4.14 Uniform error handler + error codes
- [x] P4.15 Structured JSON logging with `job_id`
- [x] P4.16 Log filter redacting `X-LLM-Key`
- [x] P4.17 `cli export-openapi` → `web/lib/openapi.json`
- [x] P4.18 CI step: fail on stale `openapi.json`
- [x] P4.19 Contract tests for all endpoints and error codes
- [x] P4.20 Rate-limit, TTL and concurrency tests
- [x] P4.21 Full pipeline test on mocked mini-site
- [x] P4.22 Deployed to Render; real 15-page job verified via Swagger (done in Phase 7)
- [x] P4.23 PR merged, tag `v0.4.0`

## P5 AI report engine
- [x] P5.01 `LLMProvider` protocol
- [x] P5.02 `FakeProvider` (deterministic, schema-valid output)
- [x] P5.03 `GeminiProvider` (server key, JSON schema output, error classes)
- [x] P5.04 `GroqProvider` (server key, JSON output, error classes)
- [x] P5.05 `ClaudeProvider` BYOK (haiku-5-5 map, opus-5-5 reduce, refusal handling)
- [x] P5.06 Provider router: chain, skip-on-quota, retries with backoff
- [x] P5.07 Token estimation + per-page trimming
- [x] P5.08 Priority-based page selection within budget
- [x] P5.09 Strategy: single-pass
- [x] P5.10 Strategy: batched map-reduce (3-5 pages per map call)
- [x] P5.11 `PageNotes` + `Report` Pydantic schemas
- [x] P5.12 Prompt: site-type classification
- [x] P5.13 Prompt: map
- [x] P5.14 Prompt: reduce
- [x] P5.15 Prompt: single-pass
- [x] P5.16 Prompt: citation repair
- [x] P5.17 `PROMPT_VERSION` recorded in report meta
- [x] P5.18 Bangla (`bn`) output instructions
- [x] P5.19 Citation validation, coverage score, repair below 80%
- [x] P5.20 Length tier: auto selection + override
- [x] P5.21 `not_found`, reading time, meta assembly
- [x] P5.22 Pipeline `summarizing` stage
- [x] P5.23 BYOK headers wired; key wiped after use
- [x] P5.24 `completed_partial` when chain exhausted
- [x] P5.25 `cli report <url> [--lang] [--provider]`
- [x] P5.26 `scripts/eval_report.py`
- [x] P5.27 Tests: both strategies with `FakeProvider`
- [x] P5.28 Tests: fallback chain + partial completion
- [x] P5.29 Tests: citation validation + length tiers
- [x] P5.30 Test: keys never appear in logs
- [x] P5.31 Eval on real sites saved to `docs/evals/<date>.md`, criteria met (2 sites en + bn by the user's choice; 3 more seen in earlier runs)
- [x] P5.32 Bangla reports reviewed by the user (2 sites)
- [x] P5.33 Deployed; Render env has Gemini + Groq keys (done in Phase 7)
- [x] P5.34 PR merged, tag `v0.5.0`

## P6 Web experience
- [x] P6.01 Design tokens, typography, dark mode
- [x] P6.02 Layout shell, header, footer (GitHub link)
- [x] P6.03 `api-types.ts` generated via openapi-typescript
- [x] P6.04 Typed API client + error mapping
- [x] P6.05 TanStack Query hooks (`useCreateJob`, `useJob`, `useResult`)
- [x] P6.06 Landing: hero + URL input with validation
- [x] P6.07 Landing: advanced options (pages, depth, language, length)
- [x] P6.08 Landing: "How it works" section
- [x] P6.09 Landing: warm-up ping + "waking server" state
- [x] P6.10 BYOK dialog (`sessionStorage`, privacy note, headers sent)
- [x] P6.11 Job page: stage stepper, counters, current URL
- [x] P6.12 Job page: warnings + every error-code state + retry
- [x] P6.13 Report view: all schema sections
- [x] P6.14 Report view: citation superscripts + hover cards
- [x] P6.15 Report view: site-type badge, reading time, meta panel, not-found box
- [x] P6.16 Report view: print stylesheet (Save as PDF)
- [x] P6.17 KB view: file tree
- [x] P6.18 KB view: Markdown viewer (no raw HTML) + copy buttons
- [x] P6.19 KB view: `llms.txt` preview + chunk inspector
- [x] P6.20 KB view: ZIP (JSZip) + JSON download
- [x] P6.21 `completed_partial` view
- [x] P6.22 Examples route + gallery (placeholder data)
- [x] P6.23 Responsive 360 px → desktop
- [x] P6.24 Accessibility: keyboard, focus, ARIA, reduced motion
- [x] P6.25 Vitest: API client, citation renderer, ZIP builder, URL validation
- [x] P6.26 Component tests for job states
- [x] P6.27 Lighthouse targets met (see ROADMAP P6) (live landing, mobile: performance 93-95, accessibility 100)
- [~] P6.28 Manual QA Chrome + Firefox (incl. PDF print) (deferred to the final QA pass; full flow checked once in the built-in browser)
- [x] P6.29 Vercel preview deployed against Render API (done in Phase 7)
- [x] P6.30 PR merged, tag `v0.6.0`

## P7 Hardening, deployment and launch
- [x] P7.00 First deployment: Render API + Vercel web (moved from P1.20-P1.22) (API https://website-crawler-2027-api.onrender.com, web https://website-crawler-2027.vercel.app)
- [x] P7.01 `render.yaml` blueprint
- [x] P7.02 Production env vars on Render and Vercel
- [x] P7.03 User-Agent includes the public repo URL
- [x] P7.04 Live SSRF suite against deployed API (9 blocked inputs + DNS-to-loopback nip.io, 2026-12-09)
- [x] P7.05 CORS locked to production + preview origins (production origin + localhost; previews not allowed on purpose)
- [x] P7.06 Live rate-limit verification (forged X-Forwarded-For bypass found and fixed; two networks get separate quotas, ADR-019)
- [x] P7.07 Dependency audit (Python + npm), issues fixed or documented
- [x] P7.08 Security headers on Vercel (set in next.config.ts; confirm on the live site)
- [x] P7.09 Cold-start UX verified live (after 17 min idle: first /health 27.5 s, then 0.3 s; the landing page retries for ~5 min showing "Waking up the server")
- [x] P7.10 Restart → "job expired" UX verified (unknown job id → error notice; polling now stops on final errors)
- [x] P7.11 Quota-exhausted path verified live (live: Gemini overloaded + Groq out of quota → completed_partial with KB and a warning)
- [x] P7.12 `generate_examples.py`; 4 varied example sites generated and reviewed
- [x] P7.13 README: hero screenshot + GIF, live link, badges
- [x] P7.14 README: features, architecture diagram, technical deep-dives
- [x] P7.15 README: "Running at $0", local setup, limitations, roadmap
- [x] P7.16 `ARCHITECTURE.md` matches implementation
- [x] P7.17 `CONTRIBUTING.md`, `CHANGELOG.md`
- [x] P7.18 Repo description, topics, social preview image (uploaded by the user)
- [x] P7.19 Final QA list (below) passed (Q.09 deferred: no Claude key)
- [x] P7.20 Running cost confirmed $0 on all dashboards (the user confirmed Render Free and Vercel Hobby)
- [x] P7.21 `v1.0.0` tag + GitHub release notes
- [x] P7.22 Repo pinned on profile (LinkedIn post dropped: the user decided not to post)
- [x] P7.23 External tester feedback recorded (a friend used the live demo: positive, no issues reported)

### Final QA list (P7.19)
- [x] Q.01 Small static site (≤ 5 pages) → brief report (berkshirehathaway.com → brief report, live)
- [x] Q.02 Medium business site → standard report with pricing/contact (plausible.io: pricing found)
- [x] Q.03 Docs site → site type `docs`, good KB chunks (fastapi.tiangolo.com)
- [x] Q.04 JS-heavy SPA → Jina fallback used, warning shown (excalidraw.com via Jina)
- [x] Q.05 Site with restrictive robots.txt → respected, clear message (linkedin.com: robots_disallowed)
- [x] Q.06 Non-existent domain → `invalid_url`/DNS error state (unresolvable_host)
- [x] Q.07 `http://localhost`, `http://169.254.169.254` → `blocked_url`
- [x] Q.08 Bangla report on 2 sites (Phase 5, reviewed by the user)
- [~] Q.09 BYOK Claude path (deferred: the user has no Claude key yet)
- [x] Q.10 ZIP opens and contains all KB files (unit test opens the ZIP; file list matches the API)
- [x] Q.11 PDF print looks clean (headless Chrome print: 5 clean pages, no UI chrome)
- [x] Q.12 Mobile (360 px) full flow (360 px checked; header fixed)
- [x] Q.13 Examples gallery works with the API stopped
