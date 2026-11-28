# Leafclutch UK website

Phase 1 is a FastAPI backend for a single-page UK site, legal pages, an enquiry form and an invite-only admin panel with drafts, review and publishing. The PRD is the PDF in the parent `build-website` folder, outside this repository; `GLOSSARY.md` defines the domain terms; `docs/schema.md` is the schema contract; `docs/adr/` holds architecture decisions.

## Skill gate

Open every task by loading the matching skill. Before the first tool call, write one line:

`Skill: <name> - <why>`

If no skill matches, write `Skill: none - <why>` and say what you will do instead. That line is the gate's completion criterion. An agent that cannot name the skill it is using has not passed the gate. Small, familiar or "just a quick edit" tasks go through the same gate.

Load the skill with the `skill` tool by its exact ID. Use the most specific matching row in the routing table; when a skill routes to another, load that next. When two rows apply, load both in the order listed. The loaded skill's instructions take precedence over this file; if they conflict, follow the skill and note the conflict. Loading is not following: complete the skill's steps and checks before you report done.

If tool work has already started without the gate, stop, load the skill, then continue. If a listed skill is unavailable in your environment, say so and ask the user to enable it; do not silently substitute your own workflow.

## Routing

| Task branch | Load |
|---|---|
| API design, endpoint work, contracts, mocks, tests, docs or deployment | `api-engineer` first; it routes to the specific Postman skill |
| Postman CLI, auth or workspace setup | `bootstrap` |
| Reproducing a dependency outage or a slow dependency | `api-simulation` |
| Database schema, data model, lifecycle, glossary or ADR change | `domain-modeling` first; add `tdd` for constraint tests |
| A feature or fix built test-first | `tdd` |
| A bug, failing test or performance regression | `diagnosing-bugs` |
| Module, interface or service-boundary design | `codebase-design` |
| A plan, decision or idea to stress-test | `grilling`; use `grill-with-docs` when ADRs and glossary entries should be produced |
| A branch, PR or work in progress to review | `code-review` |
| A PR body | `pr` |
| Secret or environment-variable placement | `variables` |
| UK GDPR/ICO, accessibility, SEO or provider/API fact-finding | `research` |
| A UI or state-model question to prototype | `prototype` |
| Admin or public UI work | `prototype` for uncertain design; `tdd` for behaviour; `code-review` before merge |
| Human-only infrastructure or credential setup (Supabase, Cloudflare, Workspace, DNS/email, CI secrets) | `wizard` |
| A Phase 1 spec or tracer-bullet tickets | `to-spec` / `to-tickets` after setup |
| A long session to hand to another agent | `handoff` |
| Writing or editing `AGENTS.md`, a skill or agent docs | `writing-for-agents` |

## Setup limits

- `setup-matt-pocock-skills` is user-invoked by design. Before `to-spec`, `to-tickets` or `triage`, ask the user to run it. It configures the issue tracker (local markdown when there is no git remote) and adds the domain-doc layout.
- `code-review` and `pr` need a git repository and remote; this checkout has `origin`, so `code-review` can run, while `pr` still needs GitHub CLI/auth.
- `setup-pre-commit` fits the Next.js frontend once it exists (Husky, lint-staged, Prettier, typecheck). The FastAPI backend uses Ruff, mypy and pytest; do not apply it to Python.
- `research` captures findings; legal wording still needs a human sign-off.
- `wizard` is for steps only the user can perform; use it for dashboards, DNS and secrets, not for code you can run.

## Other installed skills

The TypeScript test-assertion, course-exercise, article-writing, Claude Code hook and orchestration skills are for other contexts. Load them only when the user explicitly asks.

## Project facts

- Run backend commands from this `Backend/` directory: `uv sync`, `docker compose up -d db`, `uv run alembic upgrade head`, `uv run pytest -q`, `uv run alembic check`. The app exposes only `/health` at this stage.
- Schema: `docs/schema.md`. Lifecycle, RLS and enforcement boundaries live there; do not restate them in code or docs.
- Domain terms: `GLOSSARY.md`. Architecture decisions: `docs/adr/`.
- This checkout is the `UK_Leafclutch` git repository on branch `prabesh-00`; `Frontend/` and `Admin/` are placeholders.
- Open product decisions: D-3 (are software products in Phase 1?) and confirmation that Next.js remains the frontend.

## Model rule

When you spawn subagents or new agent sessions, use `opencode-go/deepseek-v4.1-flash` unless the user overrides it.
