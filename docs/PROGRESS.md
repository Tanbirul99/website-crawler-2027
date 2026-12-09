# Progress

> Live status of the project. Claude reads this first in every session and
> updates it at the end of every session. Newest session-log entry on top.

## Current status

| Field | Value |
|---|---|
| Current phase | **P7: Hardening, deployment and launch** (pre-deploy work done; deployment needs the user's accounts) |
| Also open | Deployment (P1.20-P1.22) moved to Phase 7 as P7.00 (ADR-014) |
| Next phase | P6: Web experience |
| Overall | 6 / 7 phases done (P1, P4, P5, P6 without deployment; P2, P3) |
| Last updated | 2026-12-08 |
| Live web URL | not deployed yet |
| Live API URL | not deployed yet |
| GitHub repo | https://github.com/Tanbirul99/website-crawler-2027 (public) |

## Phase tracker

| Phase | Status | Tag | Notes |
|---|---|---|---|
| P1 Foundation and walking skeleton | Done | v0.1.0 | Deployment items P1.20-P1.22 deferred to P7 (ADR-014) |
| P2 Crawler engine | Done | v0.2.0 | PR #1 merged |
| P3 Extraction and Developer KB | Done | v0.3.0 | PR #2 merged |
| P4 Job API and pipeline | Done | v0.4.0 | PR #3 merged; P4.22 deferred to P7 |
| P5 AI report engine | Done | v0.5.0 | PR #4; P5.33 deferred to P7 |
| P6 Web experience | Done | v0.6.0 | PR #5; Lighthouse/QA deferred to the final pass |
| P7 Hardening, deployment and launch | Released v1.0.0 | 2026-12-09 | Live; user-side checks (P7.20, P7.22, P7.23) and cold start pending |

Status values: Not started · In progress · Blocked · Done

## Next step

Finish Phase 5 on branch `phase-5-report`:
Deploy (P7.00) with the user on branch `phase-7-launch`:
1. User creates free Render and Vercel accounts (GitHub login).
2. Render: New → Blueprint → this repo (uses `render.yaml`); enter
   `WC_LLM__GEMINI_API_KEY`, `WC_LLM__GROQ_API_KEY`, and after Vercel
   exists `WC_CORS_ORIGINS` (and optionally `WC_CORS_ORIGIN_REGEX`).
3. Vercel: import repo, root `web`, env `NEXT_PUBLIC_API_URL`.
4. Then live checks: P7.04-P7.06, P7.09-P7.11, Lighthouse (P6.27), PDF print
   (Q.11), small static site (Q.01), screenshot/GIF and live link in README
   (P7.13), repo description/topics (P7.18), $0 dashboards (P7.20),
   `v1.0.0` release (P7.21), LinkedIn draft (P7.22).

## Deployment notes (for P7.00)

- **Render (free plan):** New → Web Service → the repo. Root directory `api`;
  runtime Python; build command `pip install uv && uv sync --locked --no-dev`;
  start command `.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT`;
  health check path `/health`. Env vars: `WC_ENVIRONMENT=production`,
  `WC_CORS_ORIGINS=["https://<vercel-domain>"]`, `WC_JOBS__TRUST_FORWARDED_FOR=true`
  (check that Render puts the client IP first in `X-Forwarded-For`, ADR-016). If Render does not pick up
  `api/.python-version`, also set `PYTHON_VERSION` to a 3.13 release. Choose
  the **Free** instance type only.
- **Vercel (Hobby):** import the repo, root directory `web`, env var
  `NEXT_PUBLIC_API_URL=https://<render-service>.onrender.com`.
- Then put the real Vercel domain into `WC_CORS_ORIGINS` on Render.

## Pending work and open questions

- Accounts the user must create (free): Google AI Studio (Gemini key) and
  Groq for Phase 5; Render and Vercel for Phase 7.
- Check current free-tier limits of Render, Gemini, Groq and Jina Reader at
  sign-up time and record them here.
- Choose the 4 showcase sites for the examples gallery (Phase 7).
- Extraction refinements for later (not needed for Phase 3 criteria):
  page descriptions taken from listing pages can be long run-on text (use the
  first prose paragraph instead); python.org shows a site-wide "Notice: This
  page displays a fallback..." line; several python.org job pages share one
  title. `__version__` is still 0.1.0; bump it when tagging.
- Possible crawler refinements (not needed for Phase 2 criteria): paths
  starting with `_` (e.g. `/_llm-test/`) could get a low-value penalty;
  `/jobs/` and similar listing roots still rank high.

## Local environment notes

- `uv` was installed with `python -m pip install --user uv`; it is not on
  PATH, so use `python -m uv ...` (or add
  `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\LocalCache\local-packages\Python312\Scripts`
  to PATH). uv downloaded Python 3.13 for the project.
- GitHub CLI 2.106.1 installed with winget at
  `C:\Program Files\GitHub CLI\gh.exe` (new terminals have it on PATH).
  Signed in as `Tanbirul99` (keyring). Shells started before the install
  need a refreshed PATH to find `gh`.
- `.claude/launch.json` starts the API with `api/.venv/Scripts/python.exe`
  and the web app with npm. In the Claude preview, port 8000 was reported as
  unavailable and the API moved to 8001; then put
  `NEXT_PUBLIC_API_URL=http://localhost:8001` in `web/.env.local`.
- Node.js 24.15 is installed (required by Vitest 5).
- Crawl CLI: `cd api; .venv/Scripts/python.exe -m app.cli crawl <url> --max-pages 15`.

## Blockers

None.

## Session log

### 2026-12-09: v1.0.0 launch work
- Security fix found live: a forged `X-Forwarded-For` got a fresh daily
  quota. Measured Render's chain with a temporary probe
  (`<client>, <Cloudflare edge>, <Render LB>`), now read from the right with
  `WC_JOBS__FORWARDED_HOPS=3`; verified that forged headers are ignored and
  two networks get separate quotas (ADR-019).
- Live: quota-exhausted path (Gemini overloaded, Groq out of quota) ends
  `completed_partial` with the KB and a warning; PDF print is clean.
- README demo GIF and screenshots, social preview image, repo description,
  homepage and topics; ARCHITECTURE synced; version 1.0.0.
- Cold start after 17 min idle: 27.5 s for the first request, then 0.3 s.
- The user uploaded the social preview and confirmed Render Free and Vercel
  Hobby ($0). The user chose not to post on LinkedIn.
- Left: pin the repo on the profile (P7.22) and one external tester's
  feedback (P7.23).

### 2026-12-09: First deployment and live checks
- Live: web https://website-crawler-2027.vercel.app, API
  https://website-crawler-2027-api.onrender.com (Render blueprint, free plan).
- Live checks passed: health, security headers, CORS (Vercel origin only),
  SSRF suite incl. DNS-to-loopback, full job with a brief report in ~20 s,
  per-IP limit counters behind Render's proxy.
- Fixed: job page kept polling after a final error (e.g. expired job).
- Lighthouse mobile (landing): accessibility/best practices/SEO 100,
  performance 48-80 between runs (LCP 3.1-5.5 s, TBT 460 ms). Stopped
  preloading the Bangla and mono fonts. After the redeploy: landing
  performance 93-95 (LCP 1.9 s, TBT 250-300 ms), accessibility 100; the
  example page scores 76-83 (it loads a 400 KB result JSON).

### 2026-12-09: Phase 7 pre-deploy work
- `render.yaml` blueprint (free plan, uv build, health check, secrets via
  dashboard); security headers in `next.config.ts`; pip-audit and npm audit:
  no known vulnerabilities.
- `api/scripts/generate_examples.py`: 4 examples (FastAPI docs, BRAC NGO in
  Bangla, Plausible SaaS, Simon Willison blog); BRAC kept from the earlier
  run because all providers were busy this time.
- README rewritten (features, Mermaid architecture, deep-dives, $0 table,
  setup, limitations); CONTRIBUTING.md and CHANGELOG.md added.
- Local QA: error paths (DNS, blocked URLs, robots), Jina fallback, 360 px,
  light mode, keyboard focus, examples with the API stopped. Fixed the header
  wrapping on small screens.

### 2026-12-09: Phase 6 web app
- Built the UI: typed API client (`lib/api-types.ts` from OpenAPI), error
  states for every code, Query hooks with polling; landing (form, advanced
  options, BYOK dialog, How it works, examples); job page (stepper, progress,
  warnings, retry); report view (sections, citation tooltips, site-type
  badge, meta, not-found, print CSS, Bangla labels and font); KB view (file
  list, Markdown viewer without raw HTML, copy, chunk inspector, ZIP and JSON
  downloads); partial view; `/examples/[slug]` with two real examples
  (FastAPI en, BRAC bn) from `api/scripts/make_example.py`; dark mode.
- Browser test with the local API: plausible.io ended `completed_partial`
  (Gemini 503s used up the budget; UI handled it), simonwillison.net produced
  a full report. Fix: overloaded/timed-out providers are skipped at once
  (ADR-018). 18 web tests, 633 API tests pass; lint, typecheck, build pass.

### 2026-12-08: Phase 5 closed, Phase 6 started
- Phase 5 merged (PR #4), tagged `v0.5.0`. Phase 6 branch `phase-6-web`
  created; web dependencies and shadcn components added. The user paused
  here to continue in a fresh session.

### 2026-12-08: Phase 5 real-key eval
- Gemini and Groq work live. Eval (`docs/evals/2026-12-08-auto-{en,bn}.md`):
  brac.net and plausible.io in English and Bangla, all schema-valid, 100%
  citation coverage, sensible site types; LLM time 10-30 s.
- Fixes from the eval: Gemini 503 "high demand" → longer retry backoff and a
  second free Gemini model in the chain; Groq budget 4k tokens (8k TPM free
  tier); tests now clear the cached settings so they never use real keys
  from `api/.env`. ADR-017 updated.

### 2026-12-08: Phase 5 report engine (code)
- Checked the current Gemini, Groq and Claude API docs, then built
  `api/app/summarize/`: provider protocol and errors, Gemini/Groq/Claude over
  plain httpx with strict JSON schemas, `FakeProvider`, router (skip on
  429/auth/refusal, 2 retries on transient errors), budget (section-aware
  trimming, priority selection, adaptive per-page cap), single-pass and
  batched map-reduce, prompts with `PROMPT_VERSION` and Bangla rules,
  citation validation with one repair, length tiers, `not_found`, reading
  time, Markdown rendering.
- Pipeline `summarizing` stage writes the report; BYOK key dropped after
  use; no provider / exhausted chain / timeout / crash → `completed_partial`
  with the KB intact. `JobResult.report` is now the `Report` model.
- CLI `report <url> [--lang] [--provider] [--length] [--json]`;
  `scripts/eval_report.py` (manual). ADR-017. Version 0.5.0.
- 630 tests pass, 98% coverage, ruff clean. No real LLM was called: no keys
  are configured yet.

### 2026-12-08: Phase 4 job API
- Done: P4.01-P4.21 on `phase-4-jobs`. New: `jobs/store.py` (in-memory,
  TTL 60 min, 50-job cap, 2 concurrent), `jobs/pipeline.py` (states, stage
  timings, 150 s budget, `completed_partial` until Phase 5),
  `security/ratelimit.py` (per-IP daily buckets, `Retry-After`), `logs.py`
  (JSON logs, key redaction), endpoints `POST /api/jobs`,
  `GET /api/jobs/{id}`, `GET /api/jobs/{id}/result`, `GET /api/limits`,
  uniform error handler, `cli export-openapi` → `web/lib/openapi.json` with
  a CI freshness check. Version bumped to 0.4.0. Decisions: ADR-016.
- Tests: 586 passing, 98% coverage; job tests ran 5× with no flakes.
- Local end-to-end run with uvicorn: fastapi.tiangolo.com job finished in
  8 s (15 pages, 567 chunks); metadata IP rejected with `400 blocked_url`.
- P4.22 (Render deployment) deferred to Phase 7 (ADR-014).
- Later the same day: PR #3 merged after green CI; tag `v0.4.0` pushed.

### 2026-12-08: Phase 3 extraction and Developer KB
- Done: P3.01-P3.22 on `phase-3-extraction`. New `app/extract/`:
  `content.py` (trafilatura Markdown, metadata, table-cell repair,
  structural fallback), `jsdetect.py`, `jina.py` (capped, mocked in tests),
  `chunker.py` (heading-aware, 100-700 tokens, overlap, code/table safe),
  `kb.py` (pages/*.md, llms.txt, llms-full.txt, chunks.jsonl,
  manifest.json, sitemap-tree.json). Extraction runs inside the crawl loop;
  dedupe uses extracted text. New CLI: `python -m app.cli kb <url> --out <dir>`.
  Dependency: trafilatura 2.4.0 (Apache-2.0, ADR-002).
- Tests: 546 passing, 97% coverage. Golden tests for 6 handwritten fixtures
  (blog, docs, landing, pricing, SPA shell, Next.js SSR), 300-document
  chunker property test, Jina paths with respx.
- Real KB runs (15 pages each): fastapi.tiangolo.com 15 pages / 552 chunks
  in 7.4 s; python.org 15 pages / 87 chunks; brac.net 15 pages / 39 chunks.
  Problems found and fixed: lost table cells, lost landing headings, repeated
  og:title/description, "¶" in headings, and a quadratic node comparison that
  hung on a 1.7 MB page (ADR-015).
- Later the same day: PR #2 merged after green CI; tag `v0.3.0` pushed.

### 2026-12-08: Phase 1 and 2 closed
- PR #1 (Phase 2) merged into `main` with a merge commit after green CI;
  tags `v0.1.0` (on `b47fd16`) and `v0.2.0` (on the merge commit) pushed.
- `main` protected (P1.19): PR required (0 approvals, so a solo owner can
  merge), both CI checks required, no force pushes or deletion; admins can
  still bypass in an emergency.
- Secret scan of the whole history (P1.23): only `.env.example` files with
  placeholder values; no key patterns (Google, Anthropic, Groq, GitHub,
  AWS, private keys) found.
- Branch `phase-3-extraction` created.

### 2026-12-08: Phase 2 crawler engine
- Done: P2.01-P2.33 on branch `phase-2-crawler`. New modules:
  `security/ssrf.py` (syntax, DNS and post-connect peer checks),
  `crawler/normalize.py`, `robots.py` (RFC 9309), `sitemap.py` (index, gzip,
  bomb-safe), `frontier.py` (priority + section diversity), `fetcher.py`
  (manual redirects with per-hop SSRF/scope checks, size caps, throttle),
  `dedupe.py` (SHA-256 + SimHash), `html.py`, `engine.py`, `models.py`,
  and `app/cli.py crawl`. Dependencies: httpx, selectolax, protego; respx
  (dev).
- Tests: 174 passing, 98% coverage overall; every `crawler/` and
  `security/` module ≥ 92%. Mini-site integration test covers robots
  disallow, nofollow, noindex, tracking params, redirect loop, private-IP
  redirect, 404, JSON, PDF, near-duplicate post, `<base href>`. Ran the
  engine tests 10× with no flakes.
- Real crawls (15 pages, max depth 3):
  - fastapi.tiangolo.com: 15/15 accepted in 6.6 s; home, Features, About,
    Tutorial, Learn, Reference first.
  - python.org: 15/15 in 4.2 s; about, beginners, help, docs, downloads,
    community, blogs, success stories, 4 job-board pages.
  - brac.net: 15/16 (1 duplicate) in 34.6 s (457 sitemap URLs); about,
    solutions, contact, news, global impact.
- Problems found and fixed (ADR-012): trailing-slash redirect "loops",
  one section dominating the budget, SimHash threshold too strict,
  `httpx.InvalidURL` on malformed `Location` headers. CLI now prints UTF-8
  on Windows.
- Also: GitHub CLI installed (ADR-013); P1 deploy items still open.
- Decision later the same day: deploy only at the end (ADR-014).
- Next: commit + PR for Phase 2, tag `v0.1.0`, then Phase 3.

### 2026-12-08: Phase 1 local scaffold
- Done: P0.07 (plan approved); P1.01-P1.17. Repo files (gitignore,
  gitattributes, editorconfig, MIT license, README); `api/` with uv, FastAPI
  app factory, settings, `/health`, CORS (exact origins + optional regex),
  ruff, pytest (4 tests, 100% coverage); `web/` with Next.js 16.5, Tailwind 4,
  shadcn/ui (base-nova), landing page with an `ApiStatus` badge that retries
  while a sleeping API wakes up, Vitest (3 tests), Prettier, typecheck;
  GitHub Actions CI with `api` and `web` jobs.
- Verified: all API and web checks pass locally, `next build` succeeds, and
  in the browser the page shows "API online · v0.1.0" against the local API
  after retrying through the "waking up" state.
- Decisions: ADR-011 (versions, shadcn base-nova on Base UI, Node 24).
- Later the same day: committed on `main`, pushed to GitHub, first CI run green.

### 2026-12-08: Planning session
- Done: analyzed the idea; fixed constraints ($0 budget, low infra
  complexity, portfolio-first); designed the architecture and stack; wrote
  `CLAUDE.md`, `ARCHITECTURE.md`, `DECISIONS.md` (ADR-001..010),
  `ROADMAP.md` (7 phases), `CHECKLIST.md`, `WORKFLOW.md`, this file.
- Decisions: Vercel (Next.js) + Render (FastAPI); own crawler without a
  headless browser, Jina Reader fallback; Gemini → Groq free chain, Claude
  BYOK only; in-memory jobs with polling; adaptive single-pass/map-reduce
  summarization with source-id citations.
