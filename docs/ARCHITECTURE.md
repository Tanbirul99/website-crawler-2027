# Architecture

> Website Crawler 2027 turns any website into (1) a developer knowledge base and
> (2) a plain-language, citation-backed report. This document is the source of
> truth for system design. Change it through an ADR in `DECISIONS.md`.

## 1. Design principles

1. **$0 to run.** Free tiers only; paid LLMs only via the visitor's own key.
2. **Simple infra, smart logic.** Two deployable units, no queue, no DB.
   Engineering depth goes into crawling, extraction and summarization.
3. **Every stage is independently runnable.** Crawler, extractor and
   summarizer each have a CLI entry point and their own tests.
4. **Graceful degradation.** Quota gone? Fall back to another provider, then to
   a Developer-KB-only result with a clear message. Site blocks us? Return what
   we have as a partial result.
5. **Safe by default.** SSRF protection, strict limits, no secrets in logs.

## 2. System overview

```mermaid
flowchart LR
    U[Visitor browser] -->|HTTPS| W[Vercel: Next.js web app]
    U -->|fetch JSON, CORS| A[Render: FastAPI API]
    A -->|HTTP GET, polite| S[(Target website)]
    A -->|JS-heavy fallback| J[Jina Reader]
    A -->|LLM calls| G[Gemini free tier]
    A -->|fallback| Q[Groq free tier]
    A -->|BYOK only| C[Claude API]
```

- The browser loads the UI from Vercel and talks **directly** to the Render API
  (`NEXT_PUBLIC_API_URL`). Vercel runs no server logic that costs time limits.
- All secrets (Gemini/Groq keys) live only on Render.
- BYOK keys travel browser → API in a request header, are held in memory for
  the job's lifetime only, and are never logged or stored.

## 3. Repository layout

```
website-crawler-2027/
├── CLAUDE.md                  # session entry point (memory system)
├── README.md                  # portfolio front page
├── LICENSE                    # MIT
├── render.yaml                # Render blueprint (Phase 7)
├── .github/workflows/ci.yml   # lint + test + build for api and web
├── docs/                      # ROADMAP, CHECKLIST, PROGRESS, DECISIONS, ...
├── examples/                  # pre-generated outputs for showcase sites
├── api/
│   ├── pyproject.toml         # uv-managed
│   ├── app/
│   │   ├── main.py            # FastAPI app factory, CORS, routers
│   │   ├── config.py          # pydantic-settings, all limits in one place
│   │   ├── models.py          # shared Pydantic models (public contract)
│   │   ├── security/
│   │   │   ├── ssrf.py        # URL + resolved-IP validation
│   │   │   └── ratelimit.py   # in-memory per-IP daily limiter
│   │   ├── crawler/
│   │   │   ├── normalize.py   # URL canonicalization
│   │   │   ├── robots.py      # protego wrapper + sitemap discovery
│   │   │   ├── sitemap.py     # sitemap.xml / index parsing
│   │   │   ├── frontier.py    # priority queue + scoring
│   │   │   ├── fetcher.py     # httpx client, limits, redirects
│   │   │   ├── dedupe.py      # SHA-256 exact + SimHash near-duplicate
│   │   │   └── engine.py      # orchestrates a crawl, emits progress
│   │   ├── extract/
│   │   │   ├── content.py     # trafilatura → Markdown + metadata
│   │   │   ├── jsdetect.py    # "is this a JS-rendered shell?" heuristic
│   │   │   ├── jina.py        # Jina Reader fallback client
│   │   │   ├── chunker.py     # heading-aware chunking
│   │   │   └── kb.py          # builds the Developer KB (llms.txt, tree, ...)
│   │   ├── summarize/
│   │   │   ├── providers/     # base.py, gemini.py, groq.py, claude.py, fake.py
│   │   │   ├── router.py      # provider fallback chain
│   │   │   ├── budget.py      # token estimation + page selection
│   │   │   ├── strategy.py    # single-pass vs batched map-reduce
│   │   │   ├── prompts/       # versioned prompt templates (.md)
│   │   │   ├── citations.py   # source ids, validation
│   │   │   └── report.py      # report assembly + length tier
│   │   ├── jobs/
│   │   │   ├── store.py       # in-memory JobStore with TTL
│   │   │   └── pipeline.py    # crawl → extract → kb → summarize
│   │   ├── api/routes.py      # HTTP endpoints
│   │   └── cli.py             # `python -m app.cli crawl|extract|summarize`
│   ├── scripts/generate_examples.py
│   └── tests/                 # unit, integration, fixtures/ (HTML pages)
└── web/
    ├── package.json
    ├── app/
    │   ├── page.tsx           # landing: URL input, options, examples
    │   ├── jobs/[id]/page.tsx # live progress → results
    │   └── examples/[slug]/page.tsx
    ├── components/            # report/, kb/, ui/ (shadcn), progress/
    ├── lib/                   # api client, types, zip, citations
    └── public/examples/       # copied from /examples at build time
```

## 4. Processing pipeline

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> crawling
    crawling --> extracting: pages fetched (streamed)
    extracting --> building_kb
    building_kb --> summarizing
    summarizing --> completed
    crawling --> failed: fatal error (SSRF, DNS, robots disallow all)
    summarizing --> completed_partial: all LLM providers unavailable
    building_kb --> completed_partial
    completed --> [*]
    completed_partial --> [*]
    failed --> [*]
```

`completed_partial` means the Developer KB is ready but the report is not (for
example, free quota exhausted and no BYOK key). The UI explains this and offers
BYOK or the examples gallery.

Crawling and extraction are interleaved: each fetched page is extracted
immediately (links are needed to grow the frontier anyway).

### 4.1 Crawler (Phase 2)

**Scope.** Same registrable host as the start URL. `www.` and apex are treated
as the same site. Subdomains other than `www` are out of scope in v1.

**URL normalization** (`normalize.py`): lowercase scheme and host; IDNA-encode
host; drop default ports; drop fragment; remove tracking params (`utm_*`,
`gclid`, `fbclid`, `msclkid`, `mc_cid`, `mc_eid`, `ref`, `ref_src`, `_ga`, ...);
sort remaining query params; collapse duplicate slashes and dot segments;
resolve relative URLs against the page's `<base>` or URL. The trailing slash is
**kept** (ADR-012): `/docs` and `/docs/` may be different resources, and many
servers redirect one to the other.

**Skip rules** (never fetched). Non-HTTP(S) schemes (`mailto:`, `tel:`,
`javascript:`); file extensions that are not pages (documents, images, media,
archives, web assets, PDFs in v1); session and admin paths (`/login`,
`/signin`, `/signup`, `/logout`, `/cart`, `/checkout`, `/account`,
`/wp-admin`, `/wp-login.php`, `/wp-json`, `/feed`, ...); links with
`rel="nofollow"`; all links of a page whose meta robots says `nofollow`;
responses whose `Content-Type` is not HTML.

**Seeding.** The start URL is fetched first and alone, so its links set the
inlink counts that shape every later priority. URLs from `sitemap.xml` (and
sitemap indexes, gzip supported, at most 5 files) found via `robots.txt`
`Sitemap:` lines or `/sitemap.xml` are added up front with their own
priority (cap 500 URLs; off-site URLs ignored; depth = path segment count).

**robots.txt** (RFC 9309, `robots.py`, protego): 2xx → parsed for our
User-Agent token `WebsiteCrawler2027`; 4xx → everything allowed;
5xx/network error → everything disallowed (the crawl does not start).
`Crawl-delay` is honored, capped at 2 s. Pages with meta robots `noindex`
are not included (their links are still followed unless `nofollow`).

**Priority** (`frontier.py`). Max-heap on `priority = score - diversity`:

```
score = 1.0 / (1 + depth)                     # shallow pages first
      + 0.6 * keyword_bonus(path)             # about, pricing, product(s),
                                              # features, services, docs, faq,
                                              # contact, team, careers, ...
                                              # (first two segments only)
      + 0.3 * min(inlinks, 5) / 5             # pages many others link to
      + 0.2 * sitemap_priority                # <priority> if present
      - 0.5 * low_value_penalty(path)         # tags, categories, authors,
                                              # pagination, archives, search,
                                              # /YYYY/MM/ (0.5 for any query)
      - 0.3 * locale_penalty(path)            # /fr/, /de/ when the start URL
                                              # is not under that locale

diversity = 0.2 * min(pages already picked from the same section, 4)
            # section = first path segment of a page inside a folder
            # (/jobs/type/x → "jobs"); top-level pages have no section
```

Weights live in `config.py` (`ScoreWeights`) and are covered by tests with
hand-built URL sets. Updates are lazy: a URL that gains an inlink is pushed
again with its new score (stale items are skipped on pop); an item whose
section penalty grew since it was pushed is re-pushed instead of returned.
The diversity term stops one large section (a job board, a blog) from filling
the whole page budget, so the report sees the whole site.

**Politeness and limits.** Per-job concurrency 4 (1 until the start page is
done); per-host minimum delay 250 ms between request starts (or
`Crawl-delay` if larger, capped at 2 s); request timeout 10 s; max body 2 MB
(declared length checked first, then streamed and aborted beyond); max 5
redirects, each hop re-validated by the SSRF guard and the scope check, loops
detected; at most `3 × max_pages` fetch attempts; wall-clock budget 90 s;
identifying User-Agent `WebsiteCrawler2027/<version> (+<repo URL>)`.

**Deduplication** (`dedupe.py`). Exact: SHA-256 of normalized page text.
Near-duplicate: 64-bit SimHash over word 3-shingles for pages with at least
50 words; a page within Hamming distance ≤ 6 of an accepted page is marked
duplicate (ADR-012) and excluded from the KB and report (kept in the crawl
log). A redirect to an already fetched URL is also a duplicate. In Phase 2 the
text is the page body without scripts and styles; Phase 3 switches to the
extracted main content.

**Output.** `CrawlResult { start_url, site_host, pages: [FetchedPage],
skipped: [SkipRecord(url, reason, detail)], warnings, stats: CrawlStats }`,
plus progress events (`pages_done`, `pages_queued`, `current_url`).
`FetchedPage.rank` is the order in which the frontier chose the page.
Skip reasons: `robots_disallowed`, `blocked_url`, `unresolvable_host`,
`http_error`, `fetch_error`, `timeout`, `non_html`, `too_large`,
`too_many_redirects`, `out_of_scope_redirect`, `duplicate`, `noindex`.

### 4.2 Extraction and Developer KB (Phase 3)

Implementation notes and deviations (empty-cell repair, structural fallback, title
cleanup, JS shells without Jina skipped, chunk bound exception): ADR-015.

- `content.py`: trafilatura with Markdown output, links and tables kept,
  comments removed. Metadata: title, description, language, canonical URL,
  published/modified dates when present, `og:` tags, word count.
- `jsdetect.py`: page is a JS shell when extracted text < 200 chars **and**
  (an empty `#root` / `#__next` / `#app` mount node exists **or** script bytes
  > 70% of HTML). Then `jina.py` fetches `https://r.jina.ai/<url>` (rate-limited,
  max 5 fallback calls per job) and its Markdown replaces the empty result.
- `chunker.py`: split Markdown on headings, then pack sections into chunks of
  ~500 estimated tokens (estimate = chars / 4) with ~50-token overlap; each
  chunk carries `heading_path` ("Pricing > Team plan"), `url`, `page_id`.
- `kb.py` builds:
  - `pages/<slug>.md` with YAML front matter (url, title, description, lang,
    word_count, fetched_at)
  - `llms.txt` (site title, one-line description, sectioned link list with
    one-sentence page descriptions) following the llms.txt proposal
  - `llms-full.txt` (all page Markdown concatenated with separators)
  - `chunks.jsonl` (RAG-ready)
  - `manifest.json` (site info, page list, crawl stats, generator version)
  - `sitemap-tree.json` (URL path hierarchy for the UI tree)

The KB is returned as JSON by the API; the browser assembles the ZIP (JSZip),
so the server stores no files.

### 4.3 Summarization (Phase 5)

**Provider abstraction.**

```python
class LLMProvider(Protocol):
    name: str
    context_tokens: int           # usable input budget per call
    job_tokens: int               # input budget for the whole job
    def model_for(self, step: str) -> str: ...   # "map" / "reduce" / "single"
    async def generate_json(self, system: str, user: str,
                            schema: type[BaseModel], step: str) -> BaseModel: ...
```

Implementations: `GeminiProvider` (default, server key; used twice, with
`gemini-3.5-flash-lite` and the fallback `gemini-3.1-flash-lite`),
`GroqProvider` (`openai/gpt-oss-120b`, last fallback, server key), `ClaudeProvider` (BYOK only; map model
`claude-haiku-5-5`, reduce model `claude-opus-5-5`; handles
`stop_reason == "refusal"`), `FakeProvider` (deterministic, tests and CI).
Model IDs are config values, not hard-coded.

**Router.** Ordered chain per job: BYOK provider (if a key was supplied) →
Gemini → Gemini fallback model → Groq. A provider is skipped for the rest of
the job after a quota/rate-limit (429), auth or rejected-request error, a
refusal, or an overload (503/529 or a 40 s call timeout, skipped at once).
Other transient errors and unparsable output get 2 retries with a 3 s
backoff. If the chain is exhausted, the job ends `completed_partial` with
the knowledge base intact (ADR-017, ADR-018).

**Source ids.** Every accepted page gets an id `S1..Sn` in priority order.
All prompts reference pages by id only.

**Budget and page selection** (`budget.py`). Pages are taken in priority order;
each page's Markdown is trimmed to a per-page cap (default 1,500 estimated
tokens, keeping the start of each section) until the provider's input budget
is reached.

**Adaptive strategy** (`strategy.py`):
- **Single-pass** when all selected content fits in one call (typical for
  Gemini's large context): one call returns the final report.
- **Batched map-reduce** otherwise: pages are grouped into batches of 3-5 per
  map call (fewer requests → friendlier to free-tier RPM limits); each map call
  returns `PageNotes` per source id; one reduce call turns all notes into the
  report.

**Site-type classification.** The model first labels the site (`saas`,
`ecommerce`, `blog_media`, `docs`, `portfolio_personal`, `organization_ngo`,
`education`, `local_business`, `other`). The report template emphasizes
different sections per type (for example, pricing for SaaS, programs for
education, location and hours for a local business).

**Adaptive length tier.** `brief` (≈1 page), `standard` (≈3 pages),
`extended` (≈5 pages), chosen from the amount of distinct content (accepted
pages × average words, thresholds in config). The visitor can override.

**Citations** (`citations.py`). Every claim item carries `sources: ["S3"]`.
Validation drops unknown ids, removes items left with zero sources, and
computes `citation_coverage` (share of items with ≥1 valid source). A report
under 80% coverage gets one repair attempt.

**Language.** `en` or `bn`. The report schema is the same; only text fields
change language. Section titles are localized in the frontend.

Implemented details (REST calls without SDKs, per-provider budgets, error
handling, site type in the report call, citation repair, `sources` list and
`meta.model` in the report): ADR-017. Code: `api/app/summarize/`.

### 4.4 Report schema (public contract)

```
Report
├── site_name, site_url, site_type, language, length_tier
├── one_liner                  # one sentence: what this website is
├── overview: [Claim]          # what it is and who runs it
├── offerings: [Item]          # products / services / content
├── audience: [Claim]          # who it is for
├── how_it_works: [Claim]      # optional
├── pricing: [Claim]           # optional, "not found" if absent
├── contact_and_location: [Claim]
├── key_facts: [Claim]
├── trust_signals: [Claim]     # clients, awards, years, reviews mentioned
├── faq: [{question, answer: Claim}]
├── not_found: [str]           # what we looked for but could not find
├── sources: [{id, page_id, url, title}]   # resolves S1..Sn for the UI
└── meta: {pages_used, provider, model, strategy, citation_coverage,
           reading_minutes, generated_at, prompt_version}

Claim = {text: str, sources: [source_id]}
Item  = {name: str, description: str, sources: [source_id]}
```

## 5. HTTP API contract (Phase 4, extended in Phase 5)

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + warm-up ping. `{status, version}` |
| POST | `/api/jobs` | Start a job. Body `JobRequest`. Returns `202 {job_id}` |
| GET | `/api/jobs/{id}` | Status + progress (polled every ~1.5 s) |
| GET | `/api/jobs/{id}/result` | `{kb: DeveloperKB, report: Report \| null}` |
| GET | `/api/limits` | Remaining quota for this IP, server limits |

`JobRequest = {url, max_pages (≤25, default 15), max_depth (≤3),
language ("en"|"bn"), length_tier ("auto"|"brief"|"standard"|"extended"),
generate_report (bool, default true)}`.

BYOK headers: `X-LLM-Provider: claude|gemini|groq`, `X-LLM-Key: <key>`.

`JobStatus = {id, state, stage_progress {pages_done, pages_total_estimate,
current_url}, warnings: [str], error: {code, message} | null, created_at}`.

Implemented details (states, URL pre-checks, rate-limit buckets, error
codes, logging): ADR-016. Swagger UI is at `/docs`.

Errors use one shape: `{error: {code, message}}` with codes such as
`invalid_url`, `blocked_url` (SSRF), `robots_disallowed`, `rate_limited`,
`server_busy`, `job_not_found`, `job_expired`.

## 6. Limits and free-tier budget (all in `config.py`)

| Limit | Value | Why |
|---|---|---|
| Max pages per job | 25 (default 15) | Render free CPU/RAM, LLM quota |
| Max depth | 3 | Keeps crawls focused |
| Concurrent jobs | 2 (extra → `server_busy`) | 512 MB RAM |
| Per-job fetch concurrency | 4 | Politeness + memory |
| Job wall-clock budget | 150 s (crawl ≤ 90 s) | Visitor patience |
| Jobs per IP per day (server LLM key) | 5 | Protect free LLM quota |
| Jobs per IP per day (BYOK) | 20 | Protect crawler resources |
| Job result TTL | 60 min, max 50 jobs kept | Memory bound, no DB |
| Jina fallback calls per job | 5 | Free rate limit |

Render free instances sleep after inactivity and restart on deploy, which
erases in-memory jobs. This is an accepted trade-off (ADR-004); the web app
pings `/health` on landing to wake the API early.

## 7. Security

- **SSRF guard** (`security/ssrf.py`): only `http`/`https`, ports 80/443;
  reject IP-literal hosts, credentials in URLs and local names (`localhost`,
  `*.local`, `*.internal`, dotless hosts); resolve the hostname and require
  **every** address to be globally routable (blocks loopback, RFC 1918,
  link-local, CGNAT, multicast, reserved, IPv6 ULA/link-local, IPv4-mapped
  IPv6, cloud metadata); re-check every redirect hop; after connecting, check
  the peer address reported by the transport (catches DNS rebinding between
  the check and the connection).
- **Rate limiting**: per client IP (the entry Render appends to
  `X-Forwarded-For`, read from the right; forged entries on the left are
  ignored, ADR-019), daily counters in memory.
- **BYOK keys**: header only, never logged (log filter redacts `X-LLM-Key`),
  dropped from job memory after summarization.
- **CORS**: only the Vercel production and preview origins (configurable).
- **Output safety**: Markdown rendered with `react-markdown` without raw HTML;
  external links `rel="noopener noreferrer nofollow"`.
- **Secrets**: `.env` git-ignored; `.env.example` committed with placeholders.

## 8. Frontend (Phase 6)

- **Landing (`/`)**: hero, URL input with validation, advanced options
  (pages, depth, language, length), BYOK dialog, examples gallery,
  "How it works" section. Pings `/health` on mount.
- **Job page (`/jobs/[id]`)**: stage stepper (Crawling → Extracting → Building
  KB → Summarizing), live page counter and current URL, then two tabs:
  - **Report**: readable layout, site-type badge, citation superscripts with
    hover cards (page title + URL), "not found" box, reading time, language
    toggle for labels, print stylesheet for "Save as PDF".
  - **Developer KB**: file tree, Markdown viewer with copy button, `llms.txt`
    preview, chunk inspector, "Download ZIP", "Download JSON".
- **Examples (`/examples/[slug]`)**: same result view fed from static JSON, so
  the showcase works even when the API is asleep or quota is gone.
- BYOK key kept in `sessionStorage` only (cleared when the tab closes).
- Data fetching: TanStack Query with `refetchInterval` while job is active.
- Types: the API exports its OpenAPI schema to `web/lib/openapi.json`
  (`uv run python -m app.cli export-openapi`); `openapi-typescript` generates
  `web/lib/api-types.ts` from it. CI fails if the committed schema is stale
  (ADR-008).

Implemented details (dependencies, ZIP format, examples, fonts): ADR-018.

## 9. Testing strategy

| Layer | Tooling | What |
|---|---|---|
| API unit | pytest | normalize, scoring, SimHash, chunker, jsdetect, SSRF, citations, budget |
| API integration | pytest + respx (mocked HTTP) + fixture sites | full crawl of a mocked mini-site; pipeline with `FakeProvider` |
| API contract | pytest + FastAPI TestClient | endpoint shapes, error codes, rate limits |
| LLM quality (manual) | `scripts/eval_report.py` | schema validity, citation coverage, length tier on 5 real sites |
| Web unit | Vitest + Testing Library | api client, citation rendering, ZIP builder, form validation |
| Web build | `tsc --noEmit`, ESLint, `next build` | type safety, build health |
| End-to-end (manual) | QA checklist in ROADMAP Phase 6/7 | real browser against local and live API |

CI never calls real LLMs or the live internet.

## 10. Observability

Structured JSON logs (`job_id`, stage, durations, page counts, provider used,
fallbacks taken, error codes). No URLs' content and no keys in logs.
`/api/jobs/{id}` exposes per-stage timings for the UI "details" panel.
