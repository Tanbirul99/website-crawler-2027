# Website Crawler 2027: API

FastAPI service that crawls a website, builds the developer knowledge base and
writes the plain-language report. See [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```bash
uv sync
uv run fastapi dev app/main.py        # http://localhost:8000/docs

uv run pytest --cov=app --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
```

Configuration comes from environment variables prefixed with `WC_`
(see `.env.example`).
