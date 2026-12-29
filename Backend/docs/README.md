# Leafclutch UK backend documentation

This is the documentation home for the Phase 1 FastAPI backend. It explains what the service is, how a request moves through it, what the API contract guarantees, and what still has to happen before launch. The backend is the only database client for the Leafclutch UK site: it serves published landing, legal and site-settings content, accepts enquiries, and provides the invite-only admin API for drafts, review, publishing, approvals, media, staff and audit. The browser-facing sign-in, TOTP, password reset and HttpOnly session cookie belong to the Next.js BFF, which is a separate frontend deliverable.

The code is feature-complete for Phase 1 and tested locally. It is not deployed: there is no staging or production environment, no production backup and no production evidence. Read the status below before treating any operational step as done.

## Current status

Status date: 29 December 2026.

| Item                   | Status                                                                                                                                                                                                             |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Backend code           | Phase 1 slices and follow-ups B1, B2, B4, P1, P3, P4 and P5, the local Docker seed workflow, R1/R2 staff approval state and publish readiness, and the product-version author migration implemented: health, auth, public content, enquiries, admin content, approvals, media, users, audit, preview, email outbox and retention workers. |
| Test suite             | 559 tests pass against the local PostgreSQL database.                                                                                                                                                              |
| Schema                 | 27 application tables, RLS enabled on all 27, seven Alembic revisions. Code head is `334652d7d6c9`.                                                                                                                |
| API contract           | `docs/openapi.yaml` is valid OpenAPI 3.1; `tests/test_openapi_contract.py` enforces the contract shape, security and collection union.                                                                         |
| Branch                 | `prabesh-00` is the single development branch (backend and the frontend harness); `prabesh-backend` is the Backend-only delivery branch; both are pushed to origin. The follow-ups branch is retired. No production deployment. |
| Development Supabase   | At `b4e7c2a9d1f5`; the session-revocation function and the demo seed are applied. The local-only `f849fbbed994` index revision and `334652d7d6c9` product-author revision have not been applied there.                       |
| Staging and production | Not provisioned. No deployment, backup, restore, uptime alert or production RLS verification exists.                                                                                                               |
| Frontend and BFF       | `Frontend/` holds the local Next.js test harness (398 Vitest tests across 69 files covering the public site, BFF auth and admin UI); `Admin/` is a placeholder. The harness verifies the backend and is not the production frontend or part of the handover. |
| Backups                | No Supabase backup policy is active. The documented RPO is 24 hours and the RTO is 4 hours with daily backups, but neither has been tested.                                                                        |

The development Supabase project is in Singapore by the recorded P0.5 decision and is for test data only. Staging and production are planned as separate London (`eu-west-2`) projects. Do not copy production data into development.

For local Docker, after `docker compose up -d db`, `uv run alembic upgrade head` and the auth stub:

```bash
uv run python -m scripts.seed_dev --local --yes
uv run python -m scripts.seed_dev --local --reset --yes
```

`--local` ignores `.env`, inherits shell `APP_ENV` (default `development`) and refuses any other value, and accepts only a local PostgreSQL host. It creates local auth-stub profiles when needed and writes sample media under `Backend/.seed-media/`. It never contacts Supabase. Optional shell overrides, not `.env` entries, are `LEAFCLUTCH_LOCAL_SEED_DATABASE_URL` (which must remain local) and `LEAFCLUTCH_LOCAL_SEED_MEDIA_DIR`. Local stub profiles cannot sign in and the API does not serve the local media directory.

For the hosted development Supabase project, run without `--local`:

```bash
uv run python -m scripts.seed_dev --yes
uv run python -m scripts.seed_dev --reset --yes
```

Hosted mode refuses any environment other than `development` and any database host that is not the Supabase project named by `SUPABASE_URL`. Both modes create sample-only content, never print a password and never delete non-seed rows. See [backend.md](backend.md) §12 for the dataset and reset behaviour.

## Reading paths

| Audience                   | Read in this order                                                                                                                                                                                                                                                                                   |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| New backend developer      | [docs/backend.md](backend.md) sections 1–5 for the shape and request path; section 11 for configuration; section 12 for local setup and tests; then [docs/schema.md](schema.md) for the data model, [docs/adr/](adr/) for the decisions, and [docs/plan.md](plan.md) for what is done and what remains. |
| Frontend or BFF integrator | [docs/backend.md](backend.md) section 3 (request lifecycle), section 5 (endpoint catalogue), section 6 (auth), section 7 (public caching) and section 8 (enquiries); then [docs/api.md](api.md) and [docs/openapi.yaml](openapi.yaml); [docs/deployment.md](deployment.md) §4.4 is the BFF handoff.     |
| Operator                   | [docs/backend.md](backend.md) sections 2, 11, 13 and 14; then [docs/deployment.md](deployment.md) for the runbook, [docs/security-review.md](security-review.md) for launch blockers and [docs/schema.md](schema.md) for RLS and the runtime role.                                                       |
| Reviewer                   | [docs/backend.md](backend.md) sections 1, 4, 14 and 16; then [docs/api.md](api.md), [docs/openapi.yaml](openapi.yaml), [docs/schema.md](schema.md), [docs/security-review.md](security-review.md), the ADRs and [docs/plan.md](plan.md).                                                                   |

## Documentation map

| Document                                              | What it answers                                                                                                                                                                                                              |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [docs/README.md](README.md)                            | This documentation home: audience reading paths, current status and the source-of-truth rules.                                                                                                                               |
| [backend.md](backend.md)                               | The comprehensive backend guide: scope, architecture, request lifecycle, data model, endpoints, auth, caching, enquiries, media, publishing, configuration, local development, operations, security, errors and launch gaps. |
| [api.md](api.md)                                       | The narrative Phase 1 HTTP contract: conventions, roles, endpoint catalogue, collection rules, examples and known limitations.                                                                                               |
| [dashboard-endpoint.md](dashboard-endpoint.md)         | The standalone admin dashboard endpoint reference: request rules, role scoping, error envelope, field semantics and illustrative Admin and Editor response bodies.                                                          |
| [feedback/backend-followups.md](feedback/backend-followups.md) | The 10 December 2026 backend follow-up assessment and implemented record: verified state at `0611737`, old-path mapping, dashboard reconciliation and completed B1, B2, B4, P1, P3, P4 and P5 workstreams with commit proofs. |
| [handover-2026-12-29.md](handover-2026-12-29.md) | The 29 December 2026 handover: local Docker seed workflow, backend known-issues audit and B1 decision, R1/R2 staff approval request, limitation fixes, product author migration, every file changed, checks and remaining gaps. |
| [openapi.yaml](openapi.yaml)                           | The machine-readable OpenAPI 3.1 contract. This is the source of truth for paths, methods, request and response schemas, security and declared error responses.                                                              |
| [schema.md](schema.md)                                 | The schema contract: all 27 tables, lifecycle rules, approval and expiry semantics, public read rules, retention, enforcement boundaries, RLS and the least-privilege runtime role.                                          |
| [design.md](design.md)                                 | The application design gate: scope, architecture, BFF boundary, caching, modules, security bar, build sequence and closed/open decisions.                                                                                    |
| [deployment.md](deployment.md)                         | The self-hosted FastAPI, Supabase, BFF handoff, backup/restore, monitoring and production launch runbook.                                                                                                                    |
| [security-review.md](security-review.md)               | The Phase 1 security review: findings, fixes, local proofs, accepted risks, human verifications and ticket status.                                                                                                           |
| [plan.md](plan.md)                                     | The Phase 1 build plan: completed slices, current position, remaining launch work and the done log.                                                                                                                          |
| [research/supabase-auth.md](research/supabase-auth.md) | The Supabase Auth research behind ADR 0007.                                                                                                                                                                                  |
| [../GLOSSARY.md](../GLOSSARY.md)                       | The domain language: landing page, page section, service, project, proof item, approval record, enquiry, draft, published and related terms.                                                                                 |
| [../README.md](../README.md)                           | Setup, first Admin, workers and the repository layout.                                                                                                                                                                       |
| [../AGENTS.md](../AGENTS.md)                           | Contributor and agent rules for backend work, including the schema, auth and test expectations.                                                                                                                              |

### Architecture decisions

| ADR                                                                             | Decision                                                                                                                                                                                           |
| ------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [0001-fastapi-backend.md](adr/0001-fastapi-backend.md)                           | FastAPI, SQLAlchemy, Alembic, Pydantic and uv replace the PRD's Next.js route handlers and Prisma; Next.js remains the frontend and Supabase remains Postgres, Storage and Auth.                   |
| [0002-immutable-content-versioning.md](adr/0002-immutable-content-versioning.md) | Editorial content uses identity rows with draft/published pointers and append-only version rows; publishing swaps pointers and rollback republishes an older version.                              |
| [0003-custom-auth.md](adr/0003-custom-auth.md)                                   | The former custom staff-auth design. Superseded by ADR 0007; retained for history.                                                                                                                 |
| [0004-uuidv7.md](adr/0004-uuidv7.md)                                             | Application-generated RFC 9562 UUIDv7 keys without a PostgreSQL extension; `public.users.id` is the Supabase `auth.users.id` exception.                                                        |
| [0005-rls-backstop.md](adr/0005-rls-backstop.md)                                 | Deny-by-default RLS with no anon/authenticated policies is an anonymous-access backstop; Admin/Editor authorisation lives in FastAPI.                                                              |
| [0006-self-hosted-fastapi.md](adr/0006-self-hosted-fastapi.md)                   | Phase 1 runs FastAPI on a team-managed UK/London host behind a TLS reverse proxy; the backend stays host-agnostic.                                                                                 |
| [0007-supabase-auth.md](adr/0007-supabase-auth.md)                               | Supabase Auth owns staff identity; the Next.js BFF owns interactive sign-in and cookies; FastAPI verifies Bearer JWTs and requires `aal2` for admin operations.                                  |
| [0008-media-storage-consistency.md](adr/0008-media-storage-consistency.md)       | Media visibility moves are direction-aware and idempotent, upload completion verifies the stored object, and database triggers guard editorial media references.                                   |
| [0009-bff-cookie-transport.md](adr/0009-bff-cookie-transport.md)                 | The BFF stores the Supabase session in an HttpOnly cookie plus a signed admin-session cookie; tokens are never exposed to browser JavaScript, and a server-side session store is future hardening. |
| [0010-bff-client-ip-trust.md](adr/0010-bff-client-ip-trust.md)                   | The BFF forwards the visitor IP in a validated `X-Client-IP` behind the shared BFF secret; FastAPI does not trust `CF-Connecting-IP` or the socket peer, and fails closed.                     |
| [0011-deep-module-seams-and-action-shell.md](adr/0011-deep-module-seams-and-action-shell.md) | Feature-owned dashboard summaries, declared collection facts over one content workflow, one Media lifecycle/visibility policy, one published-read seam and one Admin action shell; database guards remain the last line. |
| [0012-collection-owned-facts-and-generated-admin-model.md](adr/0012-collection-owned-facts-and-generated-admin-model.md) | Enquiry uses the published-read seam, collection-owned Media declarations drive validation/reference/hydration, one content mutation workflow, and a generated Admin collection model. |

## How these documents stay in step

The OpenAPI document is the wire contract. The other documents explain decisions and operations around it; they do not replace it.

| Question                                                                                           | Source of truth                                                         |
| -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| What paths, methods, request bodies, response schemas, security schemes and declared errors exist? | `docs/openapi.yaml`                                                   |
| Why is the contract shaped this way, and what do the examples mean?                                | `docs/api.md`                                                         |
| What tables, lifecycle rules, approval gates, retention periods and RLS grants exist?              | `docs/schema.md`                                                      |
| How is the service deployed, backed up, restored and monitored?                                    | `docs/deployment.md`                                                  |
| What does the code do end to end?                                                                  | `docs/backend.md`, checked against the OpenAPI contract and the tests |

The same commit changes the OpenAPI document, `api.md` and any affected part of this guide. A contract change is not complete until all three agree. `tests/test_openapi_contract.py` validates the OpenAPI document and cross-checks the collection union, envelopes, discriminators, security, admin annotations, auth and enquiry operations, and tags and responses. A schema change also needs an Alembic revision, an update to `schema.md` or an ADR where behaviour changes, and a clean `uv run alembic check`.

Before reporting documentation or contract work, run:

```bash
uv run openapi-spec-validator docs/openapi.yaml
uv run pytest -q
```

If this guide and the OpenAPI document disagree, the OpenAPI document describes what a caller sees on the wire; fix both, and do not implement from memory.
