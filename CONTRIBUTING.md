# Contributing

Thanks for your interest! This is a small portfolio project, but issues and
pull requests are welcome.

1. Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
   [docs/WORKFLOW.md](docs/WORKFLOW.md) first.
2. Keep the hard constraints: $0 running cost, no database/queue/Docker,
   ethical crawling, SSRF protection, no Firecrawl (AGPL) code.
3. A new dependency or service needs a short ADR in
   [docs/DECISIONS.md](docs/DECISIONS.md).
4. Tests must not call a real LLM or the live internet (use `FakeProvider`
   and `respx`).
5. Before opening a PR:

   ```bash
   cd api; uv run pytest; uv run ruff check .; uv run ruff format --check .
   cd web; npm run lint; npm run typecheck; npm test; npm run build
   ```

6. Use Conventional Commits (`feat:`, `fix:`, `docs:` ...).

Never commit secrets: real keys live only in `api/.env` (git-ignored) and in
the hosting dashboards.
