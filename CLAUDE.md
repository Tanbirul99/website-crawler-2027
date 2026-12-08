# Website Crawler 2027 — Claude session guide

This file loads automatically at the start of every Claude session. It is the
entry point to the project's memory system. Keep it short and current.

## What this project is

A portfolio project (GitHub showcase) inspired by Firecrawl. The user enters any
website URL and gets two outputs:

1. **Developer Knowledge Base:** clean Markdown per page, metadata, `llms.txt` /
   `llms-full.txt`, RAG-ready JSON chunks, site tree, one-click ZIP.
2. **Plain-language Report:** a 1-5 page, citation-backed summary of the website
   for ordinary people, in English or Bangla.

## Hard constraints (never violate)

- **$0 budget.** Every service runs on a free tier. The owner never pays for LLM
  calls. Paid models are used only through the visitor's own key (BYOK).
- **Low infrastructure complexity.** No queues, no database, no Docker in v1.
  The "intelligence" lives in crawler and summarization logic, not in infra.
- **No Firecrawl code.** Firecrawl is AGPL-3.0. Use it as inspiration only.
- **Ethical crawling.** Respect `robots.txt`, rate-limit, identify the bot.
- **Security first for a public URL fetcher.** SSRF protection is mandatory.

## Stack (details and reasons: docs/ARCHITECTURE.md, docs/DECISIONS.md)

- `api/`: Python 3.13, uv, FastAPI, httpx, selectolax, trafilatura, protego,
  Pydantic. Deployed on a Render free web service.
- `web/`: Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, TanStack
  Query, react-markdown, JSZip. Deployed on Vercel Hobby.
- LLM: Gemini free tier (default) → Groq free tier (fallback) → Claude (BYOK).
- JS-heavy page fallback: Jina Reader (free).

## Session protocol (follow every session)

**Start of session**
1. Read `docs/PROGRESS.md` (current phase, last session, next step).
2. Open the current phase in `docs/ROADMAP.md` and its items in
   `docs/CHECKLIST.md`.
3. Skim recent entries in `docs/DECISIONS.md` if the task touches design.
4. Run `git status` and `git log --oneline -10` to confirm the real state.
5. Tell the user in one or two lines where the project stands and what you
   will do next, then work.

**End of session (or after each finished task)**
1. Tick finished items in `docs/CHECKLIST.md`.
2. Update `docs/PROGRESS.md`: current phase, a dated session-log entry,
   next step, blockers.
3. Record any new technical decision as an ADR in `docs/DECISIONS.md`.
4. Commit following `docs/WORKFLOW.md` (only when the user has asked for commits).

## Rules for Claude

- Do not start a new phase until the current phase's completion criteria in
  `docs/ROADMAP.md` are all met and the user agrees.
- Do not add a dependency, service, or paid feature without an ADR.
- Never commit secrets. Real keys live only in `.env` files (git-ignored) and
  in Render/Vercel dashboards.
- CI must never call a real LLM or the live internet. Use fakes and mocks.
- Prefer small, tested, working increments over large unverified changes.
- The user communicates in Bangla (romanized) and English; reply in the
  language of their latest message. Docs and code comments are in English.

## Commands (valid once Phase 1 is done)

```
# API
cd api; uv sync; uv run fastapi dev app/main.py     # http://localhost:8000/docs
cd api; uv run pytest; uv run ruff check .; uv run ruff format --check .
cd api; uv run python -m app.cli crawl https://example.com --max-pages 15

# Web
cd web; npm install; npm run dev                      # http://localhost:3000
cd web; npm run lint; npm run typecheck; npm test; npm run build
```

## Document map

| File | Purpose |
|---|---|
| `docs/PROGRESS.md` | Live status: current phase, session log, next step |
| `docs/ROADMAP.md` | The 7 phases: objectives, tasks, deliverables, criteria |
| `docs/CHECKLIST.md` | Master checklist with stable IDs (P1.01, ...) |
| `docs/ARCHITECTURE.md` | System design, data models, API contract, limits |
| `docs/DECISIONS.md` | Architecture Decision Records (ADR log) |
| `docs/WORKFLOW.md` | Implement → test → document → commit loop, Git rules |
