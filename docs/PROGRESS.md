# Progress

> Live status of the project. Claude reads this first in every session and
> updates it at the end of every session. Newest session-log entry on top.

## Current status

| Field | Value |
|---|---|
| Current phase | **P2: Crawler engine** (code complete on `phase-2-crawler`, not committed yet; PR + tag left) |
| Also open | P1.19 (branch protection) and P1.24 (tag `v0.1.0`); deployment moved to Phase 7 (ADR-014) |
| Next phase | P3: Extraction and Developer KB |
| Overall | 0 / 7 phases done (P1 and P2 each wait only on publishing steps) |
| Last updated | 2026-12-08 |
| Live web URL | not deployed yet |
| Live API URL | not deployed yet |
| GitHub repo | https://github.com/Tanbirul99/website-crawler-2027 (public) |

## Phase tracker

| Phase | Status | Tag | Notes |
|---|---|---|---|
| P1 Foundation and walking skeleton | In progress | | P1.01-P1.18 done; P1.20-P1.22 deferred to P7; P1.19, P1.24 left |
| P2 Crawler engine | In progress | | P2.01-P2.33 done; P2.34 (PR merged, tag) left |
| P3 Extraction and Developer KB | Not started | | |
| P4 Job API and pipeline | Not started | | |
| P5 AI report engine | Not started | | |
| P6 Web experience | Not started | | |
| P7 Hardening, deployment and launch | Not started | | |

Status values: Not started · In progress · Blocked · Done

## Next step

1. **Finish Phase 2:** commit the work on `phase-2-crawler` (when the user
   asks), push the branch, open a PR with `gh pr create`, wait for green CI,
   merge, tag `v0.2.0`.
2. **Finish Phase 1 without deploying:** tag `v0.1.0` on the Phase 1 commit
   (`b47fd16`) and, if the user agrees, protect `main` with required CI checks
   (P1.19). Deployment is done once, in Phase 7 (ADR-014). Render/Vercel
   settings for that step are kept below under "Deployment notes".
3. **Then Phase 3** on branch `phase-3-extraction`, starting with P3.01-P3.03.

## Deployment notes (for P7.00)

- **Render (free plan):** New → Web Service → the repo. Root directory `api`;
  runtime Python; build command `pip install uv && uv sync --locked --no-dev`;
  start command `.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT`;
  health check path `/health`. Env vars: `WC_ENVIRONMENT=production`,
  `WC_CORS_ORIGINS=["https://<vercel-domain>"]`. If Render does not pick up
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
