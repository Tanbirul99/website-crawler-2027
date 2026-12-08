# Roadmap: 7 phases from empty folder to v1.0.0

Each phase ends with something that **runs and can be tested on its own**, is
merged to `main` through a PR, and is tagged. Granular, tickable items with
stable IDs are in `CHECKLIST.md`; this file explains the why, the what, and
when a phase counts as done.

| # | Phase | Output you can try | Tag | Effort (part-time) |
|---|---|---|---|---|
| 1 | Foundation and walking skeleton | Both apps live, `/health` answers, CI green | v0.1.0 | 2-3 days |
| 2 | Crawler engine | `app.cli crawl <url>` prints a prioritized, deduplicated crawl | v0.2.0 | 4-6 days |
| 3 | Extraction and Developer KB | `app.cli kb <url> --out dir/` writes the full KB | v0.3.0 | 3-4 days |
| 4 | Job API and pipeline | Start a job with curl/Swagger, poll it, get the KB | v0.4.0 | 3-4 days |
| 5 | AI report engine | Job result includes a cited report (en/bn) | v0.5.0 | 5-7 days |
| 6 | Web experience | Full UI against the local API, examples gallery | v0.6.0 | 5-7 days |
| 7 | Hardening, deployment and launch | Public demo, polished README, release | v1.0.0 | 3-5 days |

Dependency chain: 1 → 2 → 3 → 4 → 5 → 6 → 7. Phase 6 can start its static
parts (layout, landing) once Phase 4's API contract is stable.

---

## Phase 1: Foundation and walking skeleton

**Objective.** Create a clean, professional repository where both apps build,
lint, test and deploy, before any real feature exists. Deploying a "hello
world" now removes deployment risk from the end of the project.

**Tasks**
1. Repository: `git init`, `.gitignore` (Python, Node, `.env*` except
   `.env.example`), `.editorconfig`, MIT `LICENSE`, README stub (name,
   one-line pitch, "work in progress" badge), `.gitattributes` for line
   endings.
2. API scaffold with uv: Python 3.13 pinned (`.python-version`), FastAPI app
   factory, `config.py` with pydantic-settings, `GET /health` returning
   `{status, version}`, CORS from config, `.env.example`.
3. API quality tooling: ruff (lint + format), pytest with one test for
   `/health`, `pytest-asyncio`, coverage reporting.
4. Web scaffold: Next.js (App Router, TypeScript, ESLint, Tailwind), shadcn/ui
   initialized, a placeholder landing page that calls `/health` and shows
   "API online / waking up".
5. Web quality tooling: `typecheck` script, Vitest + Testing Library with one
   component test, Prettier.
6. CI (`.github/workflows/ci.yml`): two jobs, `api` (uv sync, ruff, pytest)
   and `web` (npm ci, lint, typecheck, test, build). Runs on push and PR.
7. *(Deferred to Phase 7 by ADR-014.)* Deploy the skeleton: Render web service from `api/` (native Python, start
   command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`), Vercel project
   with root `web/` and `NEXT_PUBLIC_API_URL`. Record both URLs in
   `PROGRESS.md`.
8. Create the GitHub repository (public), push, protect `main` (require CI).

**Deliverables.** Public GitHub repo; green CI; live Vercel URL showing the
placeholder page; live Render URL answering `/health`.

**Completion criteria**
- [x] `uv run pytest` and `npm test` pass locally and in CI.
- [x] `ruff check`, `ruff format --check`, `npm run lint`, `npm run typecheck`,
      `npm run build` all pass.
- [ ] *(Deferred to Phase 7, ADR-014)* The live Vercel page shows "API online" after the Render service wakes.
- [x] No secret is committed (`git log -p | grep -i key` finds only placeholders).

**Independent test.** Run both apps locally; the page reports the API status.
(The live check moved to Phase 7, ADR-014.)

---

## Phase 2: Crawler engine

**Objective.** Build the crawler that decides **which** pages matter and fetches
them safely and politely. This is the first intellectual core of the project.

**Tasks**
1. `security/ssrf.py`: scheme/port checks, DNS resolution, blocked IP ranges
   (IPv4 and IPv6), IP-literal rejection, redirect re-validation helper.
2. `crawler/normalize.py`: canonicalization rules from ARCHITECTURE §4.1,
   scope check (same host, `www` equivalence), skip rules by extension and path.
3. `crawler/robots.py` + `crawler/sitemap.py`: fetch and parse `robots.txt`
   with protego for our User-Agent; `Crawl-delay`; discover and parse
   sitemaps and sitemap indexes (gzip supported, 500-URL cap).
4. `crawler/frontier.py`: max-heap priority queue, scoring formula with weights
   in config, lazy re-scoring on new inlinks, depth tracking, visited set.
5. `crawler/fetcher.py`: shared httpx AsyncClient, timeouts, streamed body with
   2 MB cap, content-type filter, manual redirect handling (≤5, each
   SSRF-checked and scope-checked), identifying User-Agent, per-host delay.
6. `crawler/dedupe.py`: SHA-256 exact hash; 64-bit SimHash over word
   3-shingles; Hamming distance helper.
7. `crawler/engine.py`: async worker pool (concurrency 4), wall-clock budget,
   page and depth limits, link extraction with selectolax, progress callback,
   `CrawlResult` with skip reasons and stats.
8. `app/cli.py crawl <url> [--max-pages --max-depth]`: prints a ranked table
   (score, depth, status, title) and stats.
9. Tests: unit tests for each module; an integration test crawling a mocked
   mini-site (respx) of ~15 pages with duplicates, a redirect loop, a
   disallowed path, a tracking-param duplicate, a non-HTML file and a
   private-IP redirect.

**Deliverables.** `api/app/crawler/` and `api/app/security/ssrf.py` with tests;
working `crawl` CLI.

**Completion criteria**
- [x] SSRF tests block `127.0.0.1`, `10.x`, `169.254.169.254`, `[::1]`,
      a hostname resolving to a private IP, and a redirect to one.
- [x] Normalization tests cover every rule in ARCHITECTURE §4.1.
- [x] Mini-site integration test: correct page set, robots-disallowed page
      skipped, duplicates detected, priority order puts `/about` and
      `/pricing` before `/blog/page/7`.
- [x] A crawl never exceeds `max_pages`, `max_depth` or the wall-clock budget.
- [x] Manual run of the CLI on 3 real public sites finishes in < 60 s each and
      the top-ranked pages look sensible (note results in PROGRESS.md).
- [x] Coverage of `crawler/` and `security/` ≥ 85%.

**Independent test.** `uv run python -m app.cli crawl https://example.com`.

---

## Phase 3: Extraction and Developer Knowledge Base

**Objective.** Turn fetched HTML into clean, structured, LLM-ready knowledge:
the first of the two products.

**Tasks**
1. `extract/content.py`: trafilatura → Markdown (keep tables, links, headings),
   metadata (title, description, lang, canonical, dates, og tags, word count),
   fallback to `<title>`/meta when trafilatura returns nothing.
2. `extract/jsdetect.py`: JS-shell heuristic (ARCHITECTURE §4.2) with fixture
   tests (React SPA shell, Next.js SSR page, normal blog page).
3. `extract/jina.py`: Jina Reader client with per-job cap and timeout; used
   only for pages flagged by `jsdetect`.
4. Hook extraction into the crawl loop so dedupe uses extracted text.
5. `extract/chunker.py`: heading-aware chunking with token estimate,
   overlap, `heading_path` breadcrumbs; never splits inside code blocks or
   tables when avoidable.
6. `extract/kb.py`: build `pages/*.md` with front matter, `llms.txt`,
   `llms-full.txt`, `chunks.jsonl`, `manifest.json`, `sitemap-tree.json`;
   stable slugs from URL paths.
7. Pydantic models for `ExtractedPage`, `Chunk`, `DeveloperKB` in `models.py`.
8. `app/cli.py kb <url> --out <dir>`: runs crawl + extraction and writes the KB
   to disk.
9. Tests: golden-file tests for extraction on saved HTML fixtures, chunker
   property tests (no empty chunks, size bounds, overlap), `llms.txt` format test.

**Deliverables.** `api/app/extract/` with tests; `kb` CLI producing a complete
KB folder.

**Completion criteria**
- [x] Golden tests pass for at least 5 fixture pages (blog, docs, landing,
      pricing table, SPA shell).
- [x] JS-shell fixture triggers the Jina path (mocked); normal pages never do.
- [x] Every chunk is within 100-700 estimated tokens and has `url` and
      `heading_path`.
- [x] `llms.txt` lists every accepted page exactly once with a description.
- [x] Manual `kb` run on 3 real sites; output reviewed and looks clean
      (note any extraction problems in PROGRESS.md).

**Independent test.** `uv run python -m app.cli kb https://example.com --out out/`.

---

## Phase 4: Job API and pipeline

**Objective.** Expose crawl + KB as an asynchronous HTTP service that is safe to
put on the public internet.

**Tasks**
1. Public models: `JobRequest`, `JobStatus`, `JobResult`, `ErrorResponse`,
   with validation (URL format, limits) and examples for Swagger.
2. `jobs/store.py`: in-memory store, TTL eviction, 50-job cap, thread-safe
   with asyncio locks.
3. `jobs/pipeline.py`: state machine (ARCHITECTURE §4), progress updates,
   per-stage timings, warnings collection, `completed_partial` handling,
   global wall-clock budget, concurrency cap (2 jobs, else `server_busy`).
4. Endpoints from ARCHITECTURE §5: `POST /api/jobs`, `GET /api/jobs/{id}`,
   `GET /api/jobs/{id}/result`, `GET /api/limits`.
5. `security/ratelimit.py`: per-IP daily counters (server-key vs BYOK
   buckets), client IP from first `X-Forwarded-For` hop, `429` with
   `Retry-After`.
6. Uniform error handler and error codes; structured JSON logging with
   `job_id`; log filter that redacts `X-LLM-Key`.
7. `export-openapi` CLI command writing `web/lib/openapi.json`; CI step that
   fails if it is stale.
8. Tests: endpoint contract tests, rate-limit tests, TTL eviction, concurrency
   cap, full pipeline test on the mocked mini-site.

**Deliverables.** Working job API (KB only, report = `null`), Swagger at
`/docs`, committed `openapi.json`, deployed to Render.

**Completion criteria**
- [x] Via Swagger or curl: create a job, poll it to `completed`, fetch the KB.
- [x] Invalid and SSRF URLs return `400 invalid_url` / `blocked_url`
      immediately, without network access.
- [x] 6th server-key job from one IP in a day returns `429 rate_limited`.
- [x] 3rd concurrent job returns `503 server_busy`.
- [x] Expired job returns `404 job_expired`; memory stays bounded (50 jobs).
- [ ] *(Deferred to Phase 7, ADR-014)* Deployed Render API handles a real 15-page crawl end to end.

**Independent test.** Swagger UI at `<render-url>/docs`.

---

## Phase 5: AI report engine

**Objective.** Generate the plain-language, citation-backed report with a
provider chain that costs the owner nothing. The second intellectual core.

**Tasks**
1. `summarize/providers/base.py` protocol; `fake.py` deterministic provider.
2. `gemini.py` and `groq.py` (server keys from env) with JSON-schema output,
   429/auth/5xx classification; `claude.py` for BYOK (map
   `claude-haiku-5-5`, reduce `claude-opus-5-5`, refusal handling).
   Verify each SDK's current API in its docs before coding.
3. `summarize/router.py`: provider chain per job (BYOK → Gemini → Groq),
   skip-on-quota, retries with backoff, records which provider served each
   step.
4. `summarize/budget.py`: token estimation, per-page trimming, priority-based
   page selection within the provider's budget.
5. `summarize/strategy.py`: single-pass vs batched map-reduce; `PageNotes`
   schema for the map step.
6. Prompts in `summarize/prompts/*.md` with a `PROMPT_VERSION`: site-type
   classification, map, reduce, single-pass, citation repair. Instructions
   for Bangla output.
7. `summarize/citations.py`: source-id assignment, validation, coverage score,
   one repair attempt below 80%.
8. `summarize/report.py`: length tier selection (auto/override), `Report`
   assembly, `not_found` list, reading time, meta.
9. Pipeline integration: `summarizing` stage, BYOK headers wired from the API,
   key wiped after use, `completed_partial` when the chain is exhausted.
10. `app/cli.py report <url> [--lang bn] [--provider fake|gemini|groq]`.
11. `scripts/eval_report.py`: runs 5 real sites, prints schema validity,
    citation coverage, length tier, provider, timing; results saved to
    `docs/evals/<date>.md` (manual, not in CI).
12. Tests: all logic with `FakeProvider`: both strategies, fallback chain
    (first provider 429s), citation validation, length tiers, Bangla flag
    passthrough, partial completion.

**Deliverables.** Reports in job results; `report` CLI; first eval file.

**Completion criteria**
- [x] CI passes with `FakeProvider` only; no real LLM calls in CI.
- [x] Simulated Gemini 429 falls back to Groq; both failing yields
      `completed_partial` with the KB intact.
- [x] Eval on 5 real sites: 100% schema-valid, citation coverage ≥ 90%
      average, no invented source ids, sensible site type. (Final saved
      eval: 2 sites in en + bn, user's choice; all 5 passed in earlier runs.)
- [ ] Bangla report reviewed by the user on at least 2 sites.
- [x] A typical 15-page report finishes in < 60 s on the free providers. (LLM call 10-30 s; slow sites such as brac.net need ~45 s more to crawl)
- [x] No API key appears in logs (checked with a test and by grep).

**Independent test.** `uv run python -m app.cli report https://example.com --lang bn`.

---

## Phase 6: Web experience

**Objective.** A polished, fast, accessible interface that makes both outputs
a pleasure to use, and that still impresses when the API is asleep.

**Tasks**
1. Design foundation: color tokens, typography, dark mode, layout shell,
   header/footer with GitHub link, shadcn components.
2. Typed API client from `api-types.ts`; TanStack Query hooks
   (`useCreateJob`, `useJob` with `refetchInterval` while active, `useResult`).
3. Landing page: hero, URL input with validation and normalization hints,
   advanced options (pages, depth, language, length), "How it works",
   examples gallery, warm-up ping with "waking server" state.
4. BYOK dialog: provider select, key input, `sessionStorage` only, clear
   privacy note; requests send BYOK headers.
5. Job page: stage stepper, live counters, current URL, warnings, error
   states for every error code, retry action.
6. Report view: sections per schema, site-type badge, citation superscripts
   with hover cards, "not found" box, reading time, meta panel (provider,
   strategy, coverage), print stylesheet for Save as PDF.
7. Developer KB view: file tree from `sitemap-tree.json`, Markdown viewer
   (no raw HTML), copy buttons, `llms.txt` preview, chunk inspector,
   ZIP (JSZip) and JSON downloads.
8. `completed_partial` view: KB shown, report area explains why and offers
   BYOK or examples.
9. Examples route `/examples/[slug]` reading static JSON from
   `public/examples/` (placeholder data until Phase 7 generates real ones).
10. Responsive layout (360 px → desktop), keyboard navigation, focus states,
    ARIA labels, reduced motion.
11. Tests: Vitest for API client, citation renderer, ZIP builder, URL
    validation; component tests for job states.

**Deliverables.** Complete UI working against the local API and deployed to
Vercel preview.

**Completion criteria**
- [ ] Full flow works locally: URL → progress → report + KB → ZIP + PDF.
- [ ] Every API error code has a designed UI state.
- [ ] Lighthouse (mobile) on landing: Performance ≥ 90, Accessibility ≥ 95,
      Best Practices ≥ 95, SEO ≥ 90.
- [ ] Works at 360 px width and in dark mode; keyboard-only flow possible.
- [ ] Manual QA in Chrome and Firefox: print-to-PDF of a report looks clean.
- [ ] `npm run lint`, `typecheck`, `test`, `build` pass in CI.

**Independent test.** `npm run dev` with the local API; walk the full flow.

---

## Phase 7: Hardening, deployment and launch

**Objective.** Ship a reliable public demo and a README that sells the project
in 30 seconds.

**Tasks**
0. First deployment (moved from Phase 1, ADR-014): Render web service from
   `api/` and Vercel project from `web/`, settings as listed in PROGRESS.md.
1. `render.yaml` blueprint; production env vars on Render (Gemini/Groq keys,
   CORS origins, version); Vercel production env; custom User-Agent with the
   repo URL.
2. Security review against ARCHITECTURE §7: SSRF suite re-run against the
   deployed API, CORS locked, rate limits verified live, dependency audit
   (`uv pip` audit tool or `pip-audit`, `npm audit`), security headers on Vercel.
3. Reliability: cold-start UX verified, behavior on Render restart (jobs lost
   → friendly "job expired" state), quota-exhausted path verified live.
4. `scripts/generate_examples.py`: generate 4 showcase sites (choose varied
   site types, public and crawl-friendly), save to `examples/` and
   `web/public/examples/`, review content by hand.
5. README: hero screenshot + GIF demo, live demo link, features, architecture
   diagram (Mermaid), "How the crawler decides what to read", "How the report
   stays honest (citations)", "Why no headless browser?", "Running at $0",
   local setup, API docs link, tests/CI badges, limitations, roadmap, license.
6. Docs polish: `ARCHITECTURE.md` matches reality, `CONTRIBUTING.md` (short),
   `CHANGELOG.md` from tags, repository description, topics, social preview
   image.
7. Final QA pass (QA list in CHECKLIST P7), fix-or-document every issue.
8. Release `v1.0.0` on GitHub with notes; pin the repo on the profile; draft a
   LinkedIn post (user publishes it).

**Deliverables.** Live demo, examples gallery, complete README, v1.0.0 release.

**Completion criteria**
- [ ] A first-time visitor can open the live URL and see a real report
      within ~2 minutes (including cold start), or browse examples instantly.
- [ ] All CHECKLIST items for P1-P7 are ticked or explicitly deferred with a
      reason in PROGRESS.md.
- [ ] README renders correctly on GitHub with working links, badges, GIF.
- [ ] Monthly running cost is $0 (dashboards checked, no paid plan selected).
- [ ] `v1.0.0` tag and GitHub release exist.

**Independent test.** Ask someone who has never seen the project to use the
live demo and read the README; note their feedback in PROGRESS.md.

---

## After v1.0.0 (ideas, not commitments)

- "Ask this website": chat over `chunks.jsonl` with citations.
- Shareable report links (free KV store such as Upstash Redis).
- Crawl PDFs linked from the site.
- Compare two websites side by side.
- Browser extension: "Summarize this site".
- Scheduled re-crawl with change detection (diff between KB versions).
