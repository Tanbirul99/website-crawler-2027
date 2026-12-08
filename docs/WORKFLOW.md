# Workflow

How every piece of work moves from idea to `main`. Claude and the user both
follow this.

## 1. The task loop

```
pick → plan → implement → test → document → track → commit
```

1. **Pick.** Take the next unticked item(s) of the current phase in
   `CHECKLIST.md` (the "Next step" in `PROGRESS.md` says which). Work on one
   coherent slice at a time, usually 1-4 checklist items.
2. **Plan.** If the slice touches design (new module, new dependency,
   contract change), check `ARCHITECTURE.md`; if it changes anything there,
   write an ADR first.
3. **Implement.** Small functions, type hints (Python) and strict TypeScript.
   Configurable values go in `config.py` / env, never as magic numbers.
4. **Test.** Write or update tests in the same slice. Run the relevant checks
   (section 3). A slice is not done while anything is red.
5. **Document.** Update docstrings, the README (if user-facing), and
   `ARCHITECTURE.md` (if behavior changed).
6. **Track.** Tick items in `CHECKLIST.md`; update `PROGRESS.md` (session log,
   next step).
7. **Commit.** One logical change per commit (section 4).

## 2. Definition of Done (per checklist item)

- [ ] Code implemented and matches `ARCHITECTURE.md`
- [ ] Tests added/updated; all checks in section 3 pass locally
- [ ] No secrets, no debug prints, no commented-out code
- [ ] Docs updated where behavior is visible
- [ ] Item ticked in `CHECKLIST.md`, `PROGRESS.md` updated
- [ ] Committed with a Conventional Commit message referencing the item ID

## 3. Checks

**API (`api/`)**
```
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=app --cov-report=term-missing
```

**Web (`web/`)**
```
npm run lint
npm run typecheck
npm test
npm run build
```

Rules:
- CI must not call real LLMs or the live internet. Use `FakeProvider`, respx
  mocks and saved HTML fixtures.
- Manual checks against real sites (CLI runs, evals) are recorded in
  `PROGRESS.md` or `docs/evals/`.
- Coverage target: ≥ 85% for `crawler/`, `security/`, `extract/`,
  `summarize/` logic; ≥ 75% overall API.

## 4. Git

**Branches.** `main` is always deployable and protected (CI required).
Work for phase N happens on `phase-N-<slug>` (for example
`phase-2-crawler`). Small fixes outside a phase: `fix/<slug>`, `docs/<slug>`.

**Commits** follow Conventional Commits, with the checklist ID at the end:

```
feat(crawler): add SimHash near-duplicate detection [P2.24]
fix(ssrf): re-validate IP after redirect [P2.21]
test(extract): golden tests for pricing table fixture [P3.18]
docs: record ADR-011 for chunk size change
chore(ci): cache uv dependencies
```

Types: `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `chore`, `ci`,
`build`. Scopes: `api`, `web`, `crawler`, `extract`, `summarize`, `jobs`,
`security`, `ci`, `deploy`.

**Pull requests.** One PR per phase (large phases may use 2-3). The PR
description contains: summary, checklist IDs covered, the phase's completion
criteria with ticks, screenshots for UI changes, and how it was tested.
Merge with squash or merge commit after CI is green. Tag the merge commit
`v0.N.0` at the end of each phase.

**Claude and Git.** Claude commits, pushes and opens PRs only when the user
asks. Claude never force-pushes `main`, never commits `.env` files, and
never skips hooks.

## 5. Secrets and configuration

- Real keys: only in `api/.env` / `web/.env.local` (git-ignored) and in the
  Render / Vercel dashboards.
- `.env.example` files list every variable with a placeholder and a comment.
- New env variable → add it to `config.py`, `.env.example`, and the README's
  configuration table in the same commit.

## 6. Session protocol (memory system)

The project's memory lives in the repository so any future Claude session can
resume without the old conversation:

| Memory | File | Updated when |
|---|---|---|
| Entry point + rules | `CLAUDE.md` | Rarely (constraints or protocol change) |
| Current state | `docs/PROGRESS.md` | End of every session and every finished slice |
| What is done | `docs/CHECKLIST.md` | Every finished item |
| Why things are the way they are | `docs/DECISIONS.md` | Every technical decision |
| What the system is | `docs/ARCHITECTURE.md` | Every behavior/contract change (with ADR) |
| Where we are going | `docs/ROADMAP.md` | Only if the plan changes (with ADR) |

**Start of session:** read `PROGRESS.md` → current phase in `ROADMAP.md` →
open items in `CHECKLIST.md` → `git status` / `git log` → state the plan to
the user in one or two lines.

**End of session:** tick items → add a dated session-log entry to
`PROGRESS.md` (done, decisions, problems, next step) → ADRs if needed →
commit if the user asked.

**Phase gate:** before moving to the next phase, check every completion
criterion of the current phase in `ROADMAP.md`, mark the phase done in
`PROGRESS.md`, and get the user's go-ahead.

## 7. Code conventions

**Python:** ruff defaults + `I` (imports), `B`, `UP`, `S` (security) rule sets;
type hints everywhere; Pydantic models for all data crossing module
boundaries; async I/O only (`httpx.AsyncClient`); no global mutable state
except the `JobStore` and rate limiter, which are created in the app factory.

**TypeScript:** `strict: true`; server components by default, client
components only where interaction needs them; API calls only through
`lib/api.ts`; no `any`; components in PascalCase files.

**Naming:** files `snake_case.py`, `kebab-case.tsx` for routes per Next.js,
`PascalCase.tsx` for components.
