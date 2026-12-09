# Architecture Decision Records

Every non-trivial technical decision is recorded here, newest at the bottom.
A decision is changed only by a new ADR that supersedes the old one (mark the
old one `Superseded by ADR-NNN`). Claude must add an ADR before adding a
dependency, a service, or changing anything in `ARCHITECTURE.md`.

## Template

```
## ADR-NNN: <title>
- Date: YYYY-MM-DD
- Status: Accepted | Superseded by ADR-NNN
- Context: <the problem and constraints>
- Decision: <what we chose>
- Alternatives: <what we rejected and why>
- Consequences: <trade-offs we accept>
```

---

## ADR-001: Two deployable units, Vercel + Render
- Date: 2026-12-08
- Status: Accepted
- Context: $0 budget, low infra complexity, crawls take 30-150 s, which is
  too long and too heavy for serverless functions on a free plan.
- Decision: Next.js frontend on Vercel Hobby; one FastAPI web service on
  Render free tier that does crawling, extraction and summarization. The
  browser calls the Render API directly (CORS).
- Alternatives: All-in-Vercel (function time limits, no long jobs);
  Cloudflare Workers (no Python ecosystem for extraction); a VPS (costs money).
- Consequences: Render free instances sleep when idle (cold start 30-60 s)
  and restart on deploys. Mitigated by a warm-up ping and the examples gallery.

## ADR-002: Python + FastAPI for the backend, TypeScript for the frontend
- Date: 2026-12-08
- Status: Accepted
- Context: The backend's core work is HTML parsing, content extraction and LLM
  orchestration.
- Decision: Python 3.13 managed with uv; FastAPI + Pydantic; httpx (async),
  selectolax, trafilatura, protego. Frontend in Next.js + TypeScript.
- Alternatives: Node/TypeScript everywhere (one language, but weaker
  main-content extraction libraries).
- Consequences: Two toolchains; API types are shared through OpenAPI (ADR-008).
  Shows both languages in the portfolio.

## ADR-003: Own crawler, no headless browser, Jina Reader fallback
- Date: 2026-12-08
- Status: Accepted
- Context: Firecrawl is AGPL-3.0, so its code must not be copied. Render free
  tier has about 512 MB RAM, too little for Chromium per job. Some sites
  render content with JavaScript only.
- Decision: Write our own crawler over plain HTTP (the intellectual core of the
  project). Detect JS-rendered shells with a heuristic and fetch only those
  pages through Jina Reader (free, rate-limited). Firecrawl is not used in v1.
- Alternatives: Playwright (RAM, cold-start time); Firecrawl API (one-time
  free credits, then paid).
- Consequences: Fully JS-only sites produce thinner results when the Jina
  quota is hit. The README explains this trade-off ("Why no headless browser?").

## ADR-004: In-memory job store, polling, no database
- Date: 2026-12-08
- Status: Accepted
- Context: Low complexity, $0, single instance.
- Decision: Jobs run as asyncio tasks inside the API process; state is kept in
  an in-memory `JobStore` with a 60-minute TTL and a 50-job cap. The browser
  polls `GET /api/jobs/{id}` every ~1.5 s. Results are downloaded by the
  browser; the server keeps no files.
- Alternatives: Redis/Postgres + worker queue (more services); SSE (more
  moving parts, proxies and sleeping instances make it fragile).
- Consequences: Jobs are lost on restart; no shareable permanent links in v1.
  Acceptable for a portfolio demo; listed as a post-v1 idea.

## ADR-005: LLM provider chain: Gemini → Groq, Claude via BYOK only
- Date: 2026-12-08
- Status: Accepted
- Context: The owner cannot pay for LLM usage. A public demo must still work.
- Decision: A `LLMProvider` interface with Gemini (default, server key, free
  tier), Groq (fallback, server key, free tier) and Claude (only with the
  visitor's own key; map `claude-haiku-5-5`, reduce `claude-opus-5-5`). A
  `FakeProvider` serves tests and CI. Model IDs live in config.
- Alternatives: Claude with the owner's key (costs money); a local model via
  Ollama (cannot be hosted for free).
- Consequences: Free-tier quotas and terms can change; the README tells users
  to check them. Gemini free-tier inputs may be used by Google to improve its
  products, so only public website content is ever sent, and the README says so.

## ADR-006: Adaptive summarization (single-pass or batched map-reduce)
- Date: 2026-12-08
- Status: Accepted
- Context: Providers differ in context size and free-tier requests per minute.
- Decision: Estimate tokens; if all selected content fits, use one call.
  Otherwise batch 3-5 pages per map call, then one reduce call. Pages are
  referenced by source ids (`S1..Sn`) so citations survive both paths.
- Alternatives: Always map-reduce (wasteful on large-context models, more
  requests against RPM limits); always single-pass (fails on small contexts).
- Consequences: Two code paths to test; both use the same schemas and the
  `FakeProvider`.

## ADR-007: ZIP built in the browser, PDF through print CSS
- Date: 2026-12-08
- Status: Accepted
- Context: No server storage; keep dependencies minimal.
- Decision: The API returns the KB as JSON; the browser builds the ZIP with
  JSZip. "Save as PDF" uses a print stylesheet and `window.print()`.
- Alternatives: Server-side ZIP/PDF generation (storage, memory, libraries).
- Consequences: PDF look depends on the browser's print engine; the print
  stylesheet is tested in Chrome and Firefox.

## ADR-008: Frontend types generated from the API's OpenAPI schema
- Date: 2026-12-08
- Status: Accepted
- Context: Two languages must agree on one contract.
- Decision: Pydantic models are the source of truth. A CLI command exports
  `openapi.json` into `web/lib/`; `openapi-typescript` generates
  `web/lib/api-types.ts`. CI fails if the committed schema is stale.
- Alternatives: Hand-written duplicate types (drift).
- Consequences: One extra dev dependency and one CI step.

## ADR-009: MIT license
- Date: 2026-12-08
- Status: Accepted
- Context: Portfolio project; maximize reuse; no AGPL code included.
- Decision: MIT.
- Consequences: None beyond keeping third-party code out.

## ADR-010: Git workflow: phase branches, Conventional Commits, PRs to main
- Date: 2026-12-08
- Status: Accepted
- Context: The repository history is part of the portfolio.
- Decision: `main` is always deployable. Each phase is built on
  `phase-N-<slug>` and merged through a pull request with the phase's
  completion criteria in the description. Commits follow Conventional Commits.
  Each finished phase is tagged `v0.N.0`; the launch is `v1.0.0`.
- Alternatives: Committing straight to `main` (simpler, but a weaker history).
- Consequences: Slightly more ceremony; see `WORKFLOW.md`.

## ADR-011: Versions and UI primitives chosen at scaffold time
- Date: 2026-12-08
- Status: Accepted
- Context: Phase 1 scaffolding pulled the current stable releases.
- Decision: Python 3.13 (uv-managed), FastAPI with `fastapi[standard]`,
  Next.js 16.5 (App Router, Cache Components enabled by the template),
  React 19.3, Tailwind CSS 4, shadcn/ui with its default `base-nova` style,
  which builds on Base UI primitives and the `cn` package (published by the
  shadcn-ui organization) instead of Radix and `clsx`/`tailwind-merge`.
  Vitest 5 with jsdom requires Node.js 24.15+, so Node 24 is the project
  runtime (CI and `engines`).
- Alternatives: shadcn `radix-*` styles (older default; no benefit here).
- Consequences: Next.js 16 differs from older docs; read
  `web/node_modules/next/dist/docs/` before writing Next.js code (as
  `web/AGENTS.md` says). `typecheck` runs `next typegen` first so route types
  such as `LayoutProps` exist without a full build.

## ADR-012: Crawler tuning from real-site testing
- Date: 2026-12-08
- Status: Accepted
- Context: The first crawls of real sites (fastapi.tiangolo.com, python.org,
  brac.net) exposed three problems: (1) stripping trailing slashes made
  `/docs` → `/docs/` redirects look like loops, so almost every page failed;
  (2) one large section (python.org's job board) filled most of the page
  budget; (3) SimHash distance ≤ 3 missed near-duplicates on short pages
  (a one-word edit in a 70-word text moves 5-6 bits).
- Decision: Keep trailing slashes in canonical URLs; catch real duplicates
  through redirect targets and content hashes. Add a section diversity term
  to the frontier priority (0.2 per page already picked from the same first
  path segment, capped at 4 picks) and fetch the start page first and alone.
  Raise the SimHash threshold to ≤ 6 bits (unrelated texts differ in ~32).
  Also: `httpx.InvalidURL` from a malformed `Location` header becomes a
  `fetch_error`, and any unexpected exception in one fetch skips that page
  instead of ending the crawl.
- Alternatives: Probing both slash variants (double requests); per-section
  hard quotas (rigid for small sites).
- Consequences: `/a` and `/a/` can both be queued; at most one is accepted.
  Results after the change: 15/15 pages accepted on all three sites in
  4-35 s, with pages spread across site sections.

## ADR-013: GitHub CLI for pull requests
- Date: 2026-12-08
- Status: Accepted
- Context: ADR-010 merges each phase through a pull request; the user allowed
  installing tools on this machine.
- Decision: GitHub CLI (`gh`) installed with winget for creating PRs and
  reading CI status. The user signs in with `gh auth login` themselves.
- Consequences: None for the codebase.

## ADR-014: Deploy once, at the end (Phase 7)
- Date: 2026-12-08
- Status: Accepted (amends ADR-001's "deploy the walking skeleton early" step)
- Context: The user prefers to build and push all seven phases first and
  deploy only at the end. The code has no hosting-specific dependency, and
  CI already proves that both apps install, test and build on a clean Linux
  machine.
- Decision: Phase 1's deployment items (P1.20-P1.22) move to Phase 7 as
  P7.00. Every phase still ends with green CI on GitHub.
- Alternatives: Deploy the skeleton in Phase 1 (catches hosting problems
  early, but needs accounts and upkeep before there is anything to show).
- Consequences: Hosting-specific problems (Render's 512 MB memory, cold
  starts, Python version detection, CORS between the two domains) appear
  only in Phase 7, so Phase 7 keeps extra time for them. Mitigations built in
  before then: strict memory limits (25 pages, 2 MB per page, 2 concurrent
  jobs), the `/health` warm-up, and configuration only through env vars.
  Optional: one trial deploy after Phase 4, when the job API exists.

## ADR-015: Extraction repairs, JS-shell handling and chunk bounds

- Date: 2026-12-08
- Status: Accepted
- Context: Phase 3 tests on fixtures and three real sites (fastapi.tiangolo.com,
  python.org, brac.net) showed trafilatura gaps: it drops one-word table
  cells such as "Email" (share-button filter), it drops hero/widget headings
  on landing and listing pages, and some sites repeat one `og:title` or meta
  description on every page.
- Decision:
  - Empty table cells are refilled from the matching HTML table.
  - When trafilatura keeps fewer than half of the h1-h3 headings of the
    content region (`<main>` if the page has exactly one, else `<body>`), a
    small structural converter (headings, paragraphs, lists, code, tables,
    links) is used instead; method `fallback`.
  - Page title comes from `<title>` first, then `og:title`, then `<h1>`. The
    KB strips a site-name suffix shared by most titles; a meta description
    repeated on several pages is used only for the first one.
  - A JS-shell page is accepted only if Jina Reader returns its content;
    otherwise it is skipped as `no_content` with a warning (no "enable
    JavaScript" text in the KB). Links in the Jina Markdown are followed.
  - Chunks stay within 100-700 estimated tokens; the only exception is the
    single chunk of a page shorter than 100 tokens.
  - Golden tests ignore blank lines inside code blocks: trafilatura keeps them
    only some of the time.
- Consequences: More pages use the fallback on listing-heavy sites
  (python.org 7/15, brac.net 10/15). Fallback output keeps links but may
  include carousel or widget text. Never compare selectolax nodes with `==`
  (it serializes both nodes; on a 1.7 MB page this took minutes); compare
  `mem_id`.

## ADR-016: Job API details

- Date: 2026-12-08
- Status: Accepted
- Context: Phase 4 turns the crawl and KB into a public, asynchronous HTTP API
  on one small free instance (ADR-004).
- Decision:
  - States: `queued → crawling → building_kb → summarizing → completed |
    completed_partial | failed`. Extraction runs inside the crawl, so there is
    no separate `extracting` state. Until Phase 5, a job that asks for a
    report ends as `completed_partial` with a warning; the KB is complete.
  - URLs are checked before a job is created, without network access
    (syntax, IP literals, local names, ports, credentials); a bare domain gets
    `https://`. DNS-based SSRF checks run inside the job (`blocked_url`).
  - Rate-limit buckets: `server_key` (report on the server's LLM quota, 5 a
    day) and `byok` (own key or no report, 20 a day). Rejected requests are
    not counted. `X-Forwarded-For` is trusted only when
    `WC_JOBS__TRUST_FORWARDED_FOR=true` (set on Render); verify in Phase 7
    that Render puts the real client address first.
  - Job ids are random UUIDs; results are readable by anyone with the id
    for 60 minutes. Finished jobs are evicted after the TTL or oldest-first
    above 50; running jobs never are. Expired ids are remembered (last 1000)
    to answer `job_expired` instead of `job_not_found`.
  - Errors always use `{"error": {"code", "message"}}`, including request
    validation (`400 invalid_request`) and unknown routes.
  - Logs are JSON lines on stdout for the `app` logger, with BYOK keys
    redacted from messages, extra fields and tracebacks.
  - `web/lib/openapi.json` is generated by `app.cli export-openapi`; CI fails
    if it is stale (ADR-008).
- Consequences: Restarting the server loses running jobs and counters
  (accepted for a free demo). The app version is now 0.4.0.


## ADR-017: Report engine details: REST over httpx, budgets, one-call reports
- Date: 2026-12-08
- Status: Accepted
- Context: Phase 5 needs three LLM APIs, a free-tier-friendly number of
  calls, and reports that survive a provider failing mid-job.
- Decision:
  - **No SDKs.** Gemini (`generateContent` with `responseMimeType` +
    `responseJsonSchema`), Groq (OpenAI-compatible chat completions with
    `response_format.json_schema`, `strict: true`) and Claude (Messages API
    with `output_config.format`) are called with plain `httpx`, which the
    project already uses. No new dependency.
  - **One schema for all.** Pydantic models are turned into one strict JSON
    schema subset (references inlined, all properties required,
    `additionalProperties: false`, no titles/defaults/min-max) that all three
    accept. Answers are validated with Pydantic again.
  - **Models (config, changeable via env):** `gemini-3.5-flash-lite`
    (stable, free tier), `openai/gpt-oss-120b` on Groq (strict JSON schema
    support, `reasoning_effort: low`), `claude-haiku-5-5` for map calls and
    `claude-opus-5-5` for the report (BYOK only).
  - **Budgets per provider.** Each provider has a per-call context budget and
    a per-job content budget. Gemini: 100k / 40k tokens, so 25 pages × 1,500
    tokens always fit a single call. Groq's free tier allows only a few
    thousand tokens per minute, so Groq gets one single-pass call with a
    5k-token budget and shorter page excerpts (per-page cap shrinks to an
    even share, never below 300 tokens). Map-reduce is used only when a
    provider's per-call budget is smaller than the selected content.
  - **Errors.** 429 → skip provider; 401/403 → skip; refusal or safety block
    → skip; other 4xx → skip; 5xx, 408/409, timeouts, network errors and
    invalid or truncated answers → 2 retries with backoff, then skip. If a
    provider fails mid-job, the next one redoes the whole report with its own
    budget. Error messages carry only status codes, never bodies or keys.
  - **Site type in the same call.** The model classifies the site
    (`site_type`) in the report call itself, guided by per-type emphasis
    rules in the system prompt, instead of a separate classification call
    (fewer requests against free-tier limits).
  - **Citations.** Ids are normalized (`s1`, `[S1]` → `S1`), unknown ids
    dropped, unsupported items removed; `citation_coverage` is the share of
    items that had a valid source before cleanup. Below 80%, one repair call;
    the better of the two drafts is kept; a failed repair keeps the first.
  - **Job behaviour.** The report stage stops 2 s before the job budget so a
    slow model never costs the KB; no provider, an exhausted chain, a timeout
    or a crash in the report stage all end `completed_partial` with a warning.
    The BYOK key lives only on the job until the report stage starts, then is
    dropped; `ByokKey.__repr__` hides it.
  - **Prompts** live in `app/summarize/prompts/*.md` with `PROMPT_VERSION`
    recorded in every report. Source text is wrapped in `<source id=…>` tags
    and declared as data, not instructions.
  - Tests never read real keys: an autouse fixture blanks
    `WC_LLM__GEMINI_API_KEY` / `WC_LLM__GROQ_API_KEY`.
- Verified in the first real eval (P5.31): Gemini `responseJsonSchema` and
  Groq strict `json_schema` work. Groq's free tier allows 8,000 tokens per
  minute and one report call uses about 8,000 (estimates run ~15% low), so
  Groq's budget is 4k tokens and it serves at most about one report a
  minute. Gemini often answers 503 "high demand", so retries wait 3 s and 6 s,
  and a second free Gemini model (`gemini-3.1-flash-lite`, its own quota and
  capacity) follows the first in the chain: BYOK → Gemini → Gemini fallback
  → Groq. The Claude `anthropic-version` (`2026-10-21`, from the current
  docs) is not yet tested with a real key; a wrong value makes Claude fail
  over to Gemini.
- Consequences: Reports usually cost one LLM request per job. The app
  version is now 0.5.0.

## ADR-018: Web app details (Phase 6)
- Date: 2026-12-09
- Status: Accepted
- Context: Phase 6 builds the UI for both outputs with minimal dependencies.
- Decision:
  - Dependencies: `@tanstack/react-query` (polling), `react-markdown` +
    `remark-gfm` (page Markdown with tables; raw HTML is never rendered),
    `jszip` (ZIP in the browser, ADR-007), `openapi-typescript` (dev,
    ADR-008: `npm run gen:api` writes `lib/api-types.ts`). shadcn components
    on Base UI (tabs, dialog, input, label, tooltip, ...). Fonts via
    `next/font`: Geist plus Noto Sans Bengali for Bangla reports. No
    typography plugin: a small `.markdown` stylesheet instead.
  - The ZIP mirrors the API's `kb_files()` (same paths and front matter), so
    the API sends JSON only.
  - Examples are static `public/examples/<slug>.json` files in the JobResult
    shape, made by `api/scripts/make_example.py` (real LLM call, manual) and
    loaded in the browser so the HTML stays small. Phase 7 refreshes them.
  - BYOK keys live in `sessionStorage` only and are sent as headers only
    when a report is requested.
  - Next.js 16 with `cacheComponents`: route params are read inside
    `<Suspense>`; examples use `generateStaticParams`.
  - Report engine tweak found in the browser test: HTTP 503/529 ("high
    demand") and timed-out calls now skip to the next provider at once
    (`OverloadedError`) instead of retrying the same model; the call timeout
    is 40 s. Before, two slow 503s plus a 60 s timeout used up the job budget
    before Groq was tried.
- Consequences: The FastAPI example JSON is ~2.4 MB (page text appears in
  pages, llms-full.txt and chunks); acceptable because it loads on demand.

## ADR-019: Client IP from the right of X-Forwarded-For

- **Date:** 2026-12-09
- **Status:** Accepted
- **Context:** Live testing showed that a request with a forged
  `X-Forwarded-For: 203.0.113.77` got its own fresh daily quota: the API took
  the first (leftmost) entry, which the client controls, and Render appends
  the real address after it. Anyone could have used up the shared free LLM
  quota. Render does not document its forwarding chain.
- **Decision:** Read the client from the right: the `forwarded_hops`-th entry
  from the end (`WC_JOBS__FORWARDED_HOPS`, default 1), only when
  `trust_forwarded_for` is on. Fewer entries than hops means the proxy was
  bypassed, so the socket peer is used. Measured on Render with a temporary
  probe endpoint (removed again): the header reads
  `<client>, <Cloudflare edge>, <Render load balancer>`, both proxy entries
  vary per request, and forged entries stay on the left. `render.yaml` sets
  hops to 3. Cloudflare's `True-Client-IP` also carries the client and cannot
  be forged, but it is not documented by Render, so it is not used.
  The socket peer reported by uvicorn is not safe either (it trusts the
  leftmost entry because Render sets `FORWARDED_ALLOW_IPS=*`).
- **Consequences:** Forged entries are ignored. If Render ever adds another
  proxy layer, the setting must be raised, or all visitors would share one
  quota (safe for cost, bad for visitors).

