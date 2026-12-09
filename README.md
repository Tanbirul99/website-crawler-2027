# Website Crawler 2027

> Turn any website into a developer-ready knowledge base **and** a
> plain-language, citation-backed report, at zero running cost.

[![CI](https://github.com/Tanbirul99/website-crawler-2027/actions/workflows/ci.yml/badge.svg)](https://github.com/Tanbirul99/website-crawler-2027/actions/workflows/ci.yml)
![license: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab)
![Next.js 16](https://img.shields.io/badge/next.js-16-black)
![running cost: $0](https://img.shields.io/badge/running%20cost-%240-brightgreen)

**Live demo:** [website-crawler-2027.vercel.app](https://website-crawler-2027.vercel.app) · **API docs:** [Swagger UI](https://website-crawler-2027-api.onrender.com/docs) (the free API sleeps when idle; the first request can take about a minute)

![Demo: enter a URL, watch the crawl, get a knowledge base and a cited report](docs/assets/demo.gif)

Give it a URL and you get two things:

1. **Developer Knowledge Base**: clean Markdown for every page, `llms.txt`
   and `llms-full.txt`, RAG-ready JSON chunks, metadata and a site tree,
   downloadable as one ZIP.
2. **Plain-language Report**: a 1-5 page summary of what the website is, what
   it offers, who it is for, pricing and contact details, for ordinary
   people. Every claim links to the page it came from. English or Bangla.

## Features

- **Polite, focused crawler**: respects `robots.txt` and crawl delays,
  reads sitemaps, ranks links so the pages that matter (about, pricing,
  docs, contact) are read first, skips near-duplicates (SimHash).
- **Clean extraction**: trafilatura plus repairs for lost headings and
  tables; JavaScript-only pages fall back to Jina Reader (free).
- **Knowledge base for LLMs**: heading-aware chunks (~500 tokens with
  overlap), `llms.txt` index, per-page Markdown with front matter.
- **Honest AI report**: source ids on every claim, unknown ids dropped,
  coverage measured, one automatic repair when citations are weak.
- **Free AI provider chain**: Gemini → a second Gemini model → Groq on free
  tiers; visitors can bring their own Claude, Gemini or Groq key.
- **Safe public URL fetcher**: SSRF protection with DNS and per-redirect
  checks, rate limits per IP, keys never logged.
- **Polished web app**: live progress, citation hover cards, Save as PDF,
  file browser for the KB, ZIP download built in the browser, dark mode.

## Screenshots

| Report with citations | Report in Bangla |
|---|---|
| ![A plain-language report generated from plausible.io](docs/assets/report.png) | ![The BRAC report written in Bangla](docs/assets/report-bn.png) |

Browse the saved examples without waiting:
[FastAPI docs](https://website-crawler-2027.vercel.app/examples/fastapi),
[BRAC (Bangla)](https://website-crawler-2027.vercel.app/examples/brac),
[Plausible](https://website-crawler-2027.vercel.app/examples/plausible),
[Simon Willison's blog](https://website-crawler-2027.vercel.app/examples/simonwillison).

## Architecture

```mermaid
flowchart LR
  user([Visitor]) --> web["Web app<br/>Next.js on Vercel"]
  web -- "POST /api/jobs, poll status" --> api["API<br/>FastAPI on Render (free)"]
  subgraph job [One job, in memory]
    crawl["Crawl<br/>robots.txt, sitemap, ranking"] --> extract["Extract<br/>trafilatura / Jina fallback"]
    extract --> kb["Knowledge base<br/>Markdown, llms.txt, chunks"]
    kb --> report["Report<br/>budget, prompts, citations"]
  end
  api --> job
  report -- "free tiers" --> llm["Gemini → Gemini fallback → Groq<br/>or the visitor's own key"]
  web -- "ZIP built in the browser" --> zip[(KB ZIP)]
```

No database, no queue, no Docker: jobs live in memory for 60 minutes. The
intelligence is in the crawler and the summarizer, not the infrastructure.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and the decision log
[docs/DECISIONS.md](docs/DECISIONS.md).

## How the crawler decides what to read

With a budget of 15-25 pages, order matters. Every discovered link gets a
priority score: keywords in the URL and link text (about, pricing,
services, docs, contact), how many pages link to it, whether the sitemap
lists it, minus penalties for low-value pages (tags, archives, login,
legal), other languages and sections already covered. The frontier always
crawls the best-scoring page next, at most 3 clicks deep.

## How the report stays honest

Pages are numbered `S1..Sn` in priority order and every claim the model
writes must cite them. The API then drops ids that do not exist, removes
claims left without a source, and measures citation coverage. Below 80% it
asks the model once to repair the citations. The web app turns each id into
a footnote that shows the page title and links to it, and the report lists
what the site does **not** say (for example, no prices) instead of guessing.

## Why no headless browser?

A headless browser needs hundreds of MB of RAM and seconds per page; the
free API host has 512 MB. Most sites render their content on the server, so
plain HTTP plus good extraction covers them. Pages that are empty without
JavaScript are detected and read through Jina Reader instead.

## Running at $0

| Part | Service | Free tier |
|---|---|---|
| Web | Vercel Hobby | Static and server rendering |
| API | Render free web service | 512 MB, sleeps after 15 minutes idle (about 1 minute to wake) |
| Report | Gemini and Groq free tiers | A few reports per visitor per day |
| JS pages | Jina Reader | Free, no key |

Paid models are used only with the visitor's own key (BYOK). Only public
website content is sent to the AI providers.

## Local development

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 24.

```bash
# API: http://localhost:8000/docs
cd api
uv sync
cp .env.example .env        # add free Gemini/Groq keys for reports
uv run fastapi dev app/main.py

# Web: http://localhost:3000
cd web
npm install
cp .env.example .env.local
npm run dev
```

Command line:

```bash
cd api
uv run python -m app.cli crawl https://example.com --max-pages 15
uv run python -m app.cli kb https://example.com --out ./kb
uv run python -m app.cli report https://example.com --lang bn
```

Tests (CI never calls a real LLM or the live internet):

```bash
cd api; uv run pytest; uv run ruff check .
cd web; npm run lint; npm run typecheck; npm test; npm run build
```

## Limitations

- At most 25 pages per job, 3 clicks deep, about 2.5 minutes per job.
- Jobs and results are kept in memory for 60 minutes; a restart of the free
  API host loses them.
- Free AI quotas are small and shared; reports can fail when they run out
  (the knowledge base is still delivered). Bring your own key for more.
- Pages behind logins, paywalls or heavy bot protection cannot be read.
- AI summaries can contain mistakes; every claim links to its source so it
  can be checked.

## Roadmap

Built in 7 phases: see [docs/ROADMAP.md](docs/ROADMAP.md) and
[docs/PROGRESS.md](docs/PROGRESS.md). Ideas after v1.0: chat over the
knowledge base, shareable report links, PDF crawling, comparing two sites.

## License

[MIT](LICENSE). Inspired by Firecrawl, but contains none of its code.
