# Progress

> Live status of the project. Claude reads this first in every session and
> updates it at the end of every session. Newest session-log entry on top.

## Current status

| Field | Value |
|---|---|
| Current phase | **P1: Foundation and walking skeleton** (in progress: local work done, publishing and deployment left) |
| Next phase | P2: Crawler engine |
| Overall | 0 / 7 phases done |
| Last updated | 2026-12-08 |
| Live web URL | not deployed yet |
| Live API URL | not deployed yet |
| GitHub repo | not created yet |

## Phase tracker

| Phase | Status | Tag | Notes |
|---|---|---|---|
| P1 Foundation and walking skeleton | In progress | | P1.01-P1.17 done; P1.18-P1.24 need the user's accounts |
| P2 Crawler engine | Not started | | |
| P3 Extraction and Developer KB | Not started | | |
| P4 Job API and pipeline | Not started | | |
| P5 AI report engine | Not started | | |
| P6 Web experience | Not started | | |
| P7 Hardening, deployment and launch | Not started | | |

Status values: Not started · In progress · Blocked · Done

## Next step

Finish Phase 1 (P1.18-P1.24). Nothing is committed yet.

1. **First commits (Claude, once the user asks):** commit the planning docs on
   `main` (`docs: project plan and architecture`), then create
   `phase-1-foundation` and commit the skeleton there.
2. **GitHub (user):** create an empty public repo `website-crawler-2027`
   (no README/license/gitignore), share the URL. Claude adds the remote and
   pushes both branches, then the user opens the PR (gh CLI is not installed).
3. **Render (user, free plan):** New → Web Service → the repo.
   Root directory `api`; runtime Python; build command
   `pip install uv && uv sync --locked --no-dev`; start command
   `.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT`;
   health check path `/health`. Env vars: `WC_ENVIRONMENT=production`,
   `WC_CORS_ORIGINS=["https://<vercel-domain>"]`. If Render does not pick up
   `api/.python-version`, also set `PYTHON_VERSION` to a 3.13 release.
   Choose the **Free** instance type only.
4. **Vercel (user, Hobby):** import the repo, root directory `web`, env var
   `NEXT_PUBLIC_API_URL=https://<render-service>.onrender.com`.
5. Update `WC_CORS_ORIGINS` on Render with the real Vercel domain; open the
   Vercel URL and confirm "API online" (P1.22).
6. Protect `main` with required CI checks (P1.19), merge the PR, tag `v0.1.0`.

## Pending work and open questions

- Accounts the user must create (free): GitHub, Vercel, Render now;
  Google AI Studio (Gemini key) and Groq for Phase 5.
- Check current free-tier limits of Render, Gemini, Groq and Jina Reader at
  sign-up time and record them here.
- Choose the 4 showcase sites for the examples gallery (Phase 7).

## Local environment notes

- `uv` was installed with `python -m pip install --user uv`; it is not on
  PATH, so use `python -m uv ...` (or add
  `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\LocalCache\local-packages\Python312\Scripts`
  to PATH). uv downloaded Python 3.13 for the project.
- `.claude/launch.json` starts the API with `api/.venv/Scripts/python.exe`
  and the web app with npm. In the Claude preview, port 8000 was reported as
  unavailable and the API moved to 8001; then put
  `NEXT_PUBLIC_API_URL=http://localhost:8001` in `web/.env.local`.
- Node.js 24.15 is installed (required by Vitest 5).

## Blockers

None. Steps 2-6 above wait on the user's accounts.

## Session log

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
- Problems: `uv` not on PATH (see notes); `gh` not installed, so PRs are
  opened in the GitHub web UI.
- Next: commits, GitHub repo, Render + Vercel deployment (see Next step).

### 2026-12-08: Planning session
- Done: analyzed the idea; fixed constraints ($0 budget, low infra
  complexity, portfolio-first); designed the architecture and stack; wrote
  `CLAUDE.md`, `ARCHITECTURE.md`, `DECISIONS.md` (ADR-001..010),
  `ROADMAP.md` (7 phases), `CHECKLIST.md`, `WORKFLOW.md`, this file.
- Decisions: Vercel (Next.js) + Render (FastAPI); own crawler without a
  headless browser, Jina Reader fallback; Gemini → Groq free chain, Claude
  BYOK only; in-memory jobs with polling; adaptive single-pass/map-reduce
  summarization with source-id citations.
