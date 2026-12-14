# Leafclutch UK website

Phase 1 is implemented: a FastAPI backend for a single-page UK site, legal pages, an enquiry form and an invite-only admin panel with drafts, review and publishing. Phase 2 adds service, project, blog and careers pages; Phase 3 adds an AI assistant.

The PRD is `../Leafclutch UK Website — Product Requirements Document (1).pdf`, outside this repository. The outer `build-website/AGENTS.md` points to it. If the PRD must travel with the code, copy it into `Backend/docs/`.

## Repo map

- `Backend/`: FastAPI, SQLAlchemy, Alembic, schema, tests.
- `Backend/docs/schema.md`: the schema contract, lifecycle, enforcement boundaries and RLS setup.
- `Backend/docs/adr/`: architecture decisions.
- `Backend/GLOSSARY.md`: domain terms.
- `Admin/`: placeholder for the production admin app.
- `Frontend/`: local Next.js test harness used to verify the backend; not the production frontend and not part of the handover. The handover is `Backend/docs/`.

Subproject rules: read `Backend/AGENTS.md` before backend work. `Frontend/AGENTS.md` covers the harness. `Admin/AGENTS.md` joins when the production admin app has code. Root rules win on security, privacy and shared conventions; the subproject file wins on its own domain.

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

- `setup-matt-pocock-skills` is user-invoked by design. Before `to-spec`, `to-tickets` or `triage`, ask the user to run it. It configures the issue tracker (GitHub for this repository) and the domain-doc layout.
- `code-review` can run against `origin/main`. `pr` also needs GitHub CLI authentication and a pushed branch.
- `setup-pre-commit` fits the Next.js frontend once it exists (Husky, lint-staged, Prettier, typecheck). The FastAPI backend uses Ruff, mypy and pytest; do not apply it to Python.
- `research` captures findings; legal wording still needs a human sign-off.
- `wizard` is for steps only the user can perform; use it for dashboards, DNS and secrets, not for code you can run.

## Shared standards

- State what the source says — the contract, code, schema or PRD. Where it says nothing about a value, route, label, mapping or behaviour, leave it open, say it is unknown, and ask the owner. Label any inference as an inference and confirm it before it reaches code, docs or a contract.
- British English. No invented prices, client names, logos, figures, testimonials or certifications.
- FastAPI is the only database client. The public site reads published content only; Admin/Editor checks happen on the server; enquiries are Admin-only.
- Secrets live in the environment or a secret manager, never in the repository, browser code or logs.
- Follow `Backend/docs/schema.md` for the data model, lifecycle, approval gates, soft deletes, retention and RLS. A schema change needs a migration and a docs or ADR update.
- Enquiries are personal data: retain for 24 months, then hard-delete. Audit logs are append-only and retained for 12 months; they never contain message contents, tokens or passwords.
- Work on the current branch. Do not push, merge, rebase or rewrite history without the user's word; never force-push.
- Run the relevant tests before reporting; backend commands are in `Backend/AGENTS.md`.

## Closed decisions

- D-3 is closed: software products are placeholder-only in Phase 1 and remain unpublished without approval.
- Next.js is confirmed as the frontend and BFF.

## Model rule

When you spawn subagents or new agent sessions, use `opencode-go/deepseek-v4.1-flash` unless the user overrides it.
