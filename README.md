# Website Crawler 2027

> Turn any website into a developer-ready knowledge base **and** a
> plain-language, citation-backed report, at zero running cost.

![status: work in progress](https://img.shields.io/badge/status-work%20in%20progress-orange)
![license: MIT](https://img.shields.io/badge/license-MIT-blue)

Give it a URL and you get two things:

1. **Developer Knowledge Base:** clean Markdown for every page, `llms.txt`,
   RAG-ready chunks, metadata and a one-click ZIP.
2. **Plain-language Report:** a 1-5 page summary of what the website is, what
   it offers, who it is for, pricing and contact details. Every claim links
   to its source page. Available in English and Bangla.

## Status

Under active development. See [docs/ROADMAP.md](docs/ROADMAP.md) for the
7-phase plan and [docs/PROGRESS.md](docs/PROGRESS.md) for the current state.

## Tech stack

| Part | Technology | Hosting |
|---|---|---|
| API (`api/`) | Python 3.13, FastAPI, httpx, trafilatura | Render (free) |
| Web (`web/`) | Next.js, TypeScript, Tailwind CSS, shadcn/ui | Vercel (free) |
| AI | Gemini and Groq free tiers, Claude with your own key | |

Design details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Local development

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 24.

```bash
# API: http://localhost:8000/docs
cd api
uv sync
uv run fastapi dev app/main.py

# Web: http://localhost:3000
cd web
npm install
npm run dev
```

Copy `api/.env.example` to `api/.env` and `web/.env.example` to
`web/.env.local` and adjust as needed.

## License

[MIT](LICENSE)
