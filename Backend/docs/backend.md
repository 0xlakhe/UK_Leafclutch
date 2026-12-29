# Leafclutch UK backend guide

Status: 28 November 2026. The Phase 1 backend is implemented and tested locally. It is not deployed, production is not provisioned, and the development Supabase project is one migration behind the code. This guide describes what exists and labels the parts that are production-only or unverified.

This is the narrative guide for a new backend developer, a frontend or BFF integrator, an operator and a reviewer. It explains the service end to end and points to the documents that own the detailed contract. The wire contract is [`docs/openapi.yaml`](openapi.yaml); the narrative API contract is [`docs/api.md`](api.md); the data model is [`docs/schema.md`](schema.md); deployment and operations are [`docs/deployment.md`](deployment.md). If this guide and the OpenAPI document disagree, the OpenAPI document describes what a caller sees on the wire, and both should be fixed together.

## 1. What the backend is and is not

The backend is a FastAPI service that owns the Phase 1 website's server-side data and business rules. It is the only client of the application database. It serves the published landing page, the site layout and legal pages; accepts the public enquiry form; and exposes an invite-only admin API for content, approvals, media, staff, enquiries and audit.

The backend is not the website. The Next.js public site and `/admin` UI live in `Frontend/` and `Admin/`, which are placeholders for the frontend team. The Next.js server-side BFF owns interactive staff sign-in, TOTP verification, password reset, invite acceptance, its own HttpOnly session cookie and CSRF protection for its own forms. FastAPI accepts only a Bearer access token and sets no cookie. The BFF is a frontend deliverable; it is not included in this backend build.

### Phase 1 scope

| In scope | Out of scope |
|---|---|
| One public landing page assembled from ordered page sections | Separate Phase 2 service, project, blog or careers pages |
| Four legal pages: privacy, cookies, terms and accessibility | Client accounts, payments, CRM, marketing automation or an AI assistant |
| Public site settings: company, contact, working hours, footer, legal details and SEO defaults | Multi-language content or redirects |
| Public enquiry submission with anti-spam controls and email outbox | A public product catalogue or public product route |
| Invite-only staff auth through Supabase Auth and a Bearer JWT from the BFF | A FastAPI login, logout, MFA-verify, password-reset or cookie endpoint |
| Admin draft, review, publish, unpublish, rollback, delete and ordering | Scheduled publishing, media variants or in-place media replacement |
| Client proof approvals, legal-page approvals and product UK approvals | A WAF, third-party penetration test or recovery codes |
| Public and private media through Supabase Storage | Production provisioning, backups or frontend UI |

The PRD remains authoritative for product scope. The approved stack deviation is recorded in [ADR 0001](adr/0001-fastapi-backend.md): FastAPI with SQLAlchemy, Alembic, Pydantic and uv replaces the PRD's Next.js route handlers and Prisma. No other stack change is approved.

### Stack

| Layer | Choice |
|---|---|
| HTTP | FastAPI, Uvicorn, Pydantic v2 |
| Data | SQLAlchemy 2.0 async, asyncpg, Alembic |
| Database | PostgreSQL 15+ (tested with PostgreSQL 16), Supabase Postgres in deployed environments |
| Identity | Supabase Auth, ES256 JWTs verified against JWKS |
| Storage | Supabase Storage: public `site-media`, private `proof-evidence` |
| Email | Resend, behind a transactional outbox |
| Anti-spam | Cloudflare Turnstile, a honeypot and in-process enquiry limits |
| Errors | Sentry, optional and scrubbed |
| Tooling | uv, Ruff, mypy, pytest, openapi-spec-validator |
| Frontend | Next.js with a server-side BFF, owned by the frontend team |

## 2. Runtime architecture

The browser only reaches the Next.js origin. Next.js route handlers and server actions form the BFF: they call Supabase Auth, hold Supabase tokens server-side, and call FastAPI with `Authorization: Bearer <access token>`. FastAPI verifies the token, loads the staff profile and applies the business rules. The API, the email worker and the retention job all connect to the same database; only the API serves HTTP.

```mermaid
flowchart LR
    Visitor[Visitor] --> Edge[Cloudflare DNS, TLS and edge rules]
    Staff[Staff] --> Edge
    Edge --> Next[Next.js public site and /admin BFF]
    Next -->|sign-in, TOTP, reset, invite| Auth[Supabase Auth]
    Next -->|/api/v1 with Bearer JWT| API[FastAPI]
    API -->|JWKS verify and Admin API| Auth
    API --> DB[(Supabase Postgres<br/>London in staging and production)]
    API --> Storage[(Supabase Storage<br/>public and private buckets)]
    API --> Turnstile[Cloudflare Turnstile verify]
    API --> Mail[Resend]
    API --> Sentry[Sentry]
    API -->|publish, unpublish, rollback| Revalidate[Next.js private revalidation route]
    Worker[Email outbox worker] --> DB
    Worker --> Mail
    Retention[Retention job] --> DB
    Next --> Analytics[Plausible, subject to legal confirmation]
```

### Components and boundaries

| Component | Owns | Does not own |
|---|---|---|
| Cloudflare | DNS, DNSSEC, TLS, volumetric and per-IP edge limits, origin firewall | Staff authorisation, content rules, database access |
| Next.js BFF | Sign-in, TOTP, password reset, invite acceptance, HttpOnly session cookie, CSRF for its own forms, `X-BFF-Secret` | Business rules, database access, publishing, approvals |
| FastAPI | Bearer verification, staff profile and role checks, content lifecycle, public reads, enquiries, approvals, media, audit, revalidation hook | Passwords, TOTP secrets, browser cookies, frontend rendering |
| Supabase Auth | `auth.users`, bcrypt password hashing, email confirmation, TOTP factors, `auth.sessions` | Application role, profile display name, content permissions |
| Supabase Postgres | 27 application tables, guards, RLS, seeds, session-revocation function | Public API surface; the Data API stays off |
| Supabase Storage | Public site images and private proof evidence | Authorisation decisions; FastAPI issues and checks references |
| Resend | Visitor confirmations, internal enquiry alerts, staff invite and reset emails | Enquiry storage; sending happens after commit through the outbox |
| Turnstile | Server-side bot check on the enquiry form | Enquiry validation, consent or storage |
| Sentry | Scrubbed unhandled errors and permanent outbox failures | Request bodies, headers, emails or message content |
| Email worker | Claiming and delivering `email_outbox` rows with retries | Serving HTTP or sending inside a request |
| Retention job | 24-month enquiry deletion, 12-month audit deletion, staff link purging | Ad-hoc content deletion or backups |
| Next.js revalidation route | Invalidating frontend caches after a publish, unpublish or rollback | Rolling back a committed database change |

### Code layout

The application is feature-first. A feature package owns its router, Pydantic schemas, use cases and, where useful, focused query, adapter or policy modules. Shared infrastructure stays in `core`, `db`, `models` and `adapters`; shared response projections live in `app/core/contracts.py`; SQLAlchemy models remain shared because features share foreign keys and relationships.

```text
app/
├── main.py
├── core/              # config, errors, security, pagination, time, middleware, validation, contracts
├── db/                # session, IDs, shared Media rules, models/
├── adapters/          # external providers (Supabase Admin)
└── features/
    ├── auth/          # router, schemas, service, invite acceptance, dependencies
    ├── users/         # router, schemas, staff service, invites, invite tokens, credentials, summary
    ├── content/       # router, schemas, workflow, records, queries, publication, invariants, revalidation, summary, admin_contract, collections/
    ├── public_site/   # router, schemas, published seam, landing/site/legal projections, helpers
    ├── media/         # router, schemas, lifecycle, references, queries, storage, summary
    ├── enquiries/     # public/admin routers, schemas, submit, queries, mutations, export, delete, retention, turnstile, summary
    ├── outbox/        # templates, enqueue, sender, delivery, retention
    ├── approvals/     # router, schemas, policy, service, summary
    ├── audit/         # router, schemas, service, summary
    ├── dashboard/     # router, schemas, role-gated composition service
    └── health/        # router
```

`content/collections/` holds one small adapter per collection (`pages`, `services`, `categories`, `projects`, `proof_items`, `products`, `faqs`, `legal_pages`, `site_settings`) behind the `CollectionAdapter` seam. Each declares its payload model, payload identity/Media references, identity/version mapping, category dependency, publication gate, guard table and review summary metadata; `content/invariants.py` owns the shared workflow rules, and a missing declaration fails at class definition. `content/workflow.py` owns the complete mutation sequence, `content/queries.py` is the separate read interface, and `content/records.py` holds explicitly shared record helpers. `content/admin_contract.py` emits `docs/content-collections.json`; `app/db/models/` is the only shared persistence package; moving models into features would create circular imports around the shared foreign keys.

`app/db/media_rules.py` is the neutral shared Media rule module (visibility predicates, live public/private preconditions, public Media loading and database-guard error translation), so content, approvals and public reads do not depend on the Media feature and the collection Media-reference declarations stay acyclic. `media/references.py` derives the service-side reference map from those declarations plus approval evidence; `media/lifecycle.py` consumes it.

`public_site/published.py` is the published-read seam. It owns every public published-version query, the active Approval record gate (shared with `approvals.policy`), the approved Legal-version gate (shared with content publication invariants), live public Media resolution (from `app/db/media_rules.py`), collection payload identity/Media-field facts, payload hydration and the omit-and-log policy. It also provides Enquiry submission's approved privacy-version and published Service-title reads. `landing.py`, `site.py` and `legal.py` compose response projections only.

### Environments and topology

| Environment | FastAPI | Postgres, Auth and Storage | Frontend |
|---|---|---|---|
| Development | Local `uvicorn` | Local Docker Postgres with an `auth.users` stub, or the Singapore development Supabase project | Local Next.js |
| Staging | Self-hosted staging | London Supabase project (`eu-west-2`) | Vercel preview or staging |
| Production | Self-hosted production | London Supabase project (`eu-west-2`) | Vercel production |

Only local development exists today. The development Supabase project is in Singapore by an explicit decision and holds test data only; it is not a staging or production substitute. Staging and production are planned as separate London projects with their own Auth configuration, buckets, Resend key, Turnstile key, `BFF_SHARED_SECRET` and Sentry environment. See [ADR 0006](adr/0006-self-hosted-fastapi.md) for the hosting decision and [`docs/deployment.md`](deployment.md) for the full topology.

The FastAPI host must provide HTTPS in the UK/London region, a path-preserving reverse proxy, outbound access to Supabase, Resend, Turnstile, Sentry and the Next.js revalidation route, environment or secret-manager configuration, and a separate process or scheduled job for the workers. FastAPI sets no cookie, so proxy cookie rewriting is not needed. Run Uvicorn with `--no-access-log`; the application writes its own redacted completion line.

## 3. Request lifecycle

Every authenticated request follows the same path, whether it comes from the BFF or an operator's tooling.

1. **Edge.** Cloudflare terminates TLS and may reject a request with its own `429` before FastAPI sees it. The origin firewall should accept only Cloudflare's ranges in production; this is a launch step, not application code.
2. **BFF.** The browser posts to the Next.js origin. The BFF signs the staff member in through Supabase Auth, verifies TOTP, holds the Supabase session server-side and forwards a Bearer access token. It forwards no browser cookie. CORS is unnecessary and must not be enabled with credentials.
3. **Request context.** FastAPI's HTTP middleware assigns a UUIDv7 request id, records the start time and installs a last-resort exception handler. Every response, including an error, carries `X-Request-ID`.
4. **Bearer verification.** `HTTPBearer` extracts the token. The verifier accepts only `ES256`, resolves the key by `kid` from Supabase JWKS (cached for 10 minutes, refreshed once on an unknown key), and checks the issuer, the `authenticated` audience, expiry with 30 seconds of leeway and the required claims: `sub`, `email`, `aal`, `session_id`, `iss`, `aud`, `iat` and `exp`. Anonymous Supabase users are rejected.
5. **Profile and session.** FastAPI loads `public.users` by `sub`. A missing or disabled profile is `403 forbidden`. For every route except `POST /auth/session`, an absent `last_seen_at` or one older than 12 hours is `401 session_idle`. Authenticated staff requests refresh `last_seen_at` and record the first `aal2` enrolment.
6. **Role and second factor.** Admin routes require `aal2`; an `aal1` token gets `403 mfa_required`. The role is read only from `public.users.role`, never from a JWT claim or `user_metadata`. An Editor calling an Admin-only action gets `403 forbidden`.
7. **Service and transaction.** The route calls a service. The service validates the request, applies the lifecycle or approval rule, writes through SQLAlchemy and writes the audit row in the same transaction where the contract requires it. Database guards are the final backstop.
8. **Response.** The route serialises the response. Middleware adds `X-Request-ID`, applies `Cache-Control: no-store` to auth, admin and enquiry paths, and adds `X-Robots-Tag: noindex` to admin paths. The completion log records the request id, method, path without a query string, status and duration. Bodies, query strings, headers, email addresses, tokens and secrets are never logged.

### Authentication outcomes

| Situation | Response |
|---|---|
| Missing, malformed, wrongly issued or expired JWT | `401 invalid_token` |
| Valid JWT, but the profile's `last_seen_at` is absent or older than 12 hours | `401 session_idle` |
| Valid JWT, but no `public.users` profile or the profile is disabled | `403 forbidden` |
| Valid `aal1` token calling an admin route | `403 mfa_required` |
| Signed-in Editor calling an Admin-only route | `403 forbidden` |
| JWKS endpoint unavailable | `503 dependency_unavailable` |
| Bad or missing `X-BFF-Secret` on `POST /auth/audit` or `POST /public/enquiries` | `401 unauthorized`; `503` when the secret is not configured |
| Missing, non-IP or over-long `X-Client-IP` on `POST /public/enquiries` | `400 invalid_client_ip` |

### Roles

Roles live only in `public.users.role`. Hiding a button in the UI is not a permission; the server checks every request.

| Capability | Public | Editor | Admin |
|---|---|---|---|
| Read public content | Yes | Yes | Yes |
| Submit an enquiry | Yes | Yes | Yes |
| Read admin content and preview drafts | No | Yes | Yes |
| Create or edit drafts, submit review, upload or replace media | No | Yes | Yes |
| Publish, unpublish, rollback content or reorder a collection | No | No | Yes |
| Delete content | No | Own drafts not currently published | Yes |
| Delete media | No | Own unreferenced uploads | Yes |
| Record or revoke client approvals, approve legal pages or products | No | No | Yes |
| View or manage enquiries, notes, export, delete | No | No | Yes |
| Invite, change, disable or re-enable users | No | No | Yes |
| Edit site settings drafts | No | Yes | Yes |
| Read the audit log | No | No | Yes |

The last active Admin cannot be disabled, demoted or deleted. A service pre-check provides a friendly `409 last_admin`; a database trigger is the race-resistant guard.

### Response headers and caching

| Header | Behaviour |
|---|---|
| `X-Request-ID` | Every response. Logs and Sentry use the same id. |
| `Cache-Control` | Public content: `public, s-maxage=60, stale-while-revalidate=300`. Admin, auth, enquiry, preview and signed-URL responses: `no-store`. Public content errors: `no-store`. |
| `ETag` | Public content only, derived from the exact response body. A matching `If-None-Match` returns `304` with the same ETag and cache header and no body. |
| `X-Robots-Tag` | `noindex` on admin responses, including preview. |
| `WWW-Authenticate` | `Bearer` on `401` responses. |
| `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` | Successful public enquiry responses and `429` responses; `Retry-After` is also present on `429`. |

The cache header is applied by the public content helper, not by middleware. The `no-store` rule is applied by middleware for `/api/v1/auth/`, `/api/v1/admin/`, `/api/v1/public/enquiries` and `/api/v1/preview/`; errors also set `no-store` in the exception handlers. The `preview` prefix is a defensive holdover; the implemented preview route is under `/api/v1/admin/` and is covered there. See section 7 for the public caching flow.

### Error envelope

Every API failure uses one shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Check the highlighted fields.",
    "fields": {
      "email": "Enter a valid email address."
    },
    "request_id": "01J8Z9Y6K4Q7M2N5P8R3T6V9WX"
  }
}
```

`fields` is present only for validation errors and contains every field error together. `details` is optional structured data such as `current_version_id` or `fallback_email`. Internal details, SQL, stack traces and secrets never appear. A `500` returns `internal_error` and the request id only.

## 4. Data model and content lifecycle

The application owns 27 tables in PostgreSQL. The full table catalogue, columns, indexes and triggers are in [`docs/schema.md`](schema.md); this section explains the decisions a reader needs before using the API.

- **IDs.** Application content and operational rows use application-generated RFC 9562 UUIDv7 values. The exception is `public.users.id`, which is the Supabase `auth.users.id`; the profile copies the identity-provider id and the foreign key uses `ON DELETE RESTRICT`.
- **Time and text.** Timestamps are `timestamptz` in UTC; dates are civil dates. Approval activity is evaluated in `Europe/London`. `citext` is the only extension and is used for case-insensitive email and slug comparisons. JSONB columns are checked as objects or arrays and validated by Pydantic before publication.
- **No public database surface.** RLS is enabled on all 27 application tables with no anon or authenticated policies. FastAPI uses the `leafclutch_api` runtime role and explicit queries. The Supabase Data API stays off.

### Identity, immutable versions and pointers

Nine editorial entities use the same pattern: `page_sections`, `services`, `service_categories`, `projects`, `proof_items`, `faqs`, `legal_pages`, `products` and the singleton `site_settings`. Each has an identity table and a `*_versions` table.

The identity row is the stable address of the content: its id, slug or fixed key, creator, timestamps, soft-delete marker, sort order, and two pointers:

- `draft_version_id` points at the version being edited or reviewed.
- `published_version_id` points at the version the public site serves, or is null when the item is unpublished (unpublishing clears it and creates a draft clone).

A version row is immutable. Saving a draft inserts a new version with the next `version_number` and moves the draft pointer; the published pointer is untouched, so the live page keeps serving while an Editor works. Publishing validates the chosen stored version and swaps the published pointer. Unpublishing clears the published pointer and inserts a new draft cloned from the formerly live version. Rollback republishes an older version of the same identity. Version rows and `project_media` rows have mutation-blocking triggers; the service never edits history.

Two composite foreign keys per identity require the draft and published pointers to identify versions that belong to that same identity. This is what makes “a pointer to another item's version” impossible, not just discouraged.

```mermaid
flowchart LR
    New[Create identity<br/>first draft] --> Draft
    Draft[Draft<br/>editable] -->|save a new version| Draft
    Draft -->|submit| Review[In review]
    Review -->|edit| Draft
    Review -->|publish: Admin and gate| Published[Published<br/>public pointer set]
    Published -->|unpublish: clone live into draft| Draft
    Published -->|rollback: republish older version| Published
    Draft -->|soft delete: Admin or owning Editor| Deleted[Soft-deleted<br/>history retained]
    Published -->|unpublish, then soft delete| Deleted
```

The public pointer is the only thing public reads follow. Approval expiry does not rewrite the pointer: an expired project or proof item disappears from public reads immediately while the database row and its history remain. This keeps the history honest and makes expiry a read-time rule rather than a scheduled mutation.

### Collections and publication gates

The collection name is part of the path. Every version `data` object carries the same `collection` discriminator, and the server rejects a mismatch with `422 validation_error`.

| Collection | Identity | Create and delete | Order | Publication gate |
|---|---|---|---|---|
| `page-sections` | Fixed key, ten seeded | No create or delete | Fixed position | The section must be a published version. |
| `services` | Slug | Create; soft delete | Yes | The service category must be published. |
| `service-categories` | Slug | Create; soft delete | Yes | Cannot unpublish or delete while a published service or project references it. |
| `projects` | Slug | Create; soft delete | Yes | An active, unexpired approval on the exact version; the category must be published if one is named. |
| `proof-items` | Kind fixed on the identity | Create; soft delete | Yes | An active, unexpired approval on the exact version. |
| `faqs` | None | Create; soft delete | Yes | None. |
| `legal-pages` | Fixed key, four seeded | No create or delete | Fixed | The approver must differ from the author; the approval pair must exist on the exact version. |
| `products` | Slug | Create; soft delete | Yes | `approved_for_uk`, an approver and a timestamp on the exact version. Products are placeholder-only while no product is approved. |
| `site-settings` | Singleton `site` | No create or delete | No | Published settings only. |

Fixed collections are seeded identities: ten page sections (`hero`, `proof_figures`, `services`, `not_sure`, `featured_work`, `how_we_work`, `about`, `testimonials`, `faqs`, `contact`), four legal keys (`privacy`, `cookies`, `terms`, `accessibility`) and the `site` settings singleton. They cannot be created, deleted or reordered through the API. An Editor may soft-delete only their own draft that is not currently published; an Admin may delete any currently unpublished non-fixed item, including one in review or created by someone else. The seed migration creates identities only; it does not seed copy, services, projects or clients.

### Approvals, expiry and evidence

There are three approval mechanisms, and they are deliberately different.

| Approval | Applies to | Record | Expiry | Publication effect |
|---|---|---|---|---|
| Client proof approval | A project version or a proof-item version | `approval` row with `approved_by`, `approved_on`, optional `expires_on` and private evidence | Optional; `expires_on` may be null | Public reads require `revoked_at IS NULL`, `approved_on <= today` and `expires_on >= today` in `Europe/London`. Publishing without an active approval is `409 approval_required`; an expired record is `409 approval_expired`. |
| Legal-page approval | A legal-page version | `approver_id` and `approved_at` carried on an immutable cloned version | None in Phase 1 | The approver must differ from the author. A later draft or unpublish clone has no approval of its own and cannot be published. |
| Product UK approval | A product version | `approved_for_uk`, `approved_by_user_id` and `approved_at` carried on an immutable cloned version | None in Phase 1 | Publishing or rolling back without the approved clone is `409 approval_required`. There is no public product route in Phase 1. |

Client proof evidence must be live private media. It can never become public while referenced. Recording a replacement approval revokes the previous unrevoked row for that version in the same transaction, audits `approval.revoke` with `changes.reason = "superseded"` and then inserts the new row. A future `approved_on` is stored but is not active until that London date. Revoking hides the public item on the next read. Audit rows carry ids, dates and the evidence media id only; the client contact's name never enters audit, logs or public payloads.

Legal and product approval never mutates an existing version. The approve action clones the current draft, records the approval fields on the clone, points the draft at the clone and returns it. That is why a later draft, an unpublish clone or a rollback target needs its own approval. The database publication trigger is the final gate; the service check provides the friendly error.

### Soft delete, ordering and retention

- **Soft delete.** Editorial identities and media use `deleted_at`; public reads and admin lists exclude soft-deleted rows. Versions are retained. Fixed, legal and singleton collections cannot be deleted through the API. An Editor may delete only an item they created that is not currently published (`published_version_id` is null) and whose `draft_state` is `draft`; this is a current-pointer rule, not an ever-published history check, so an item an Admin unpublishes (clearing `published_version_id` and creating a draft clone) is eligible for the owning Editor. Another owner or a null creator returns `403 forbidden`, while fixed, currently published or `in_review` items return `409 invalid_state`. Admin may delete any currently unpublished non-fixed item. For media, Admin may delete any live unreferenced row, including one with a null or different uploader; Editor may delete only their own live unreferenced upload, with another or null uploader returning `403 forbidden` and referenced media staying live with `409 media_in_use`. Referenced categories keep returning `409 category_in_use`. Enquiries are the exception: Admin deletion is a hard delete.
- **Ordering.** Ordered collections have `draft_sort_order` and `published_sort_order`. Reordering is an Admin action and updates the published order in one transaction; it is not a content version. Page sections use fixed `position` and cannot be reordered.
- **Retention.** Retention is enforced by the daily job, not by a request.

| Data | Retention | Mechanism |
|---|---|---|
| Enquiries | 24 months | Hard delete; notes and outbox rows cascade. Admin can delete earlier. |
| Audit rows | 12 months | Delete only under the transaction-local `leafclutch.audit_retention = 'on'` exception; ordinary update and delete are blocked. |
| Delivered staff invite and password-reset outbox rows | 24 hours after delivery | Purged by the retention job, removing raw links. |
| Permanently failed staff invite and password-reset rows | 7 days | Purged by the retention job. Pending rows stay for the worker. |
| Content versions, approvals and media metadata | Indefinite in Phase 1 | Retained for history; media objects follow the media lifecycle. |

### Public read rules

There are no public database views and no anon policies. FastAPI queries published pointers directly:

- Join the identity to its published version and exclude `deleted_at IS NOT NULL`.
- Order by `published_sort_order` where the collection is ordered; page sections use `position`.
- For projects and proof items, use the published-read seam in `app/features/public_site/published.py`, including its shared active Approval record predicate; the tests execute those queries against real PostgreSQL. Enquiry submission uses the same seam for the approved privacy notice version and published Service lookup.
- For media, require `visibility = 'public'` and `deleted_at IS NULL` through the shared rule in `app/db/media_rules.py`. Private evidence is never selected.
- For legal pages, require a published pointer and the approver pair; an unapproved published pointer is still a `404`. Enquiry consent checks the same shared Legal-page approval predicate.
- For site settings, return `404` when the singleton is unpublished; `privacy_notice` is null until an approved privacy page is published.

The schema doc lists every table and rule. Read it before changing a query, a lifecycle action or a guard.

## 5. API conventions and endpoint catalogue

### Conventions

- **Base path.** Business routes use `/api/v1`. `GET /health` and `GET /health/ready` sit outside the version prefix. The OpenAPI server URL is `/`.
- **Format.** JSON only, UTF-8, `snake_case` fields. IDs are UUID strings. Timestamps are RFC 3339 UTC; dates are `YYYY-MM-DD`. Slugs are lowercase and hyphenated.
- **Versioning.** Additive changes are preferred. Removing or renaming a field, changing a type or changing an auth requirement is breaking and needs a new version.
- **Pagination.** Admin lists return `{ "items": [...], "next_cursor": "..." }`. The cursor is opaque, is passed back as `cursor`, and the default page size is 20 with a maximum of 100. Admin content lists use keyset paging in each collection's declared admin order: ordered collections by `(published_sort_order, id)`, `page-sections` by `(position, id)`, `legal-pages` by fixed rank (`privacy=0, cookies=1, terms=2, accessibility=3, else=4`) then `id`, and `site-settings` by `(settings_key, id)`. Invalid, tampered or wrong-order cursors return `422 validation_error` with `fields.cursor`. Other admin lists and content versions keep the newest-first `(created_at DESC, id DESC)` cursor. Public arrays are bounded; featured projects are capped at six.
- **Concurrency.** A draft save sends `If-Match: "<draft_version_id>"` or `expected_version_id` in the body. The two must agree if both are present. A stale or missing match returns `409 version_conflict`. The header is the recommended form.
- **Idempotency.** Phase 1 has no general `Idempotency-Key` store. Publish and approval are guarded by state and unique constraints. The enquiry form disables double-submit and the rate limiter is the backstop. Add an idempotency table only if duplicate enquiries become a real problem.
- **Errors.** The shared envelope in section 3 applies to every route. `422 validation_error` includes all field errors together.
- **Auth.** Public routes need no token. Auth routes use either no token, a Bearer token or `X-BFF-Secret`, as shown below. Admin routes require `aal2` and the stated role. Enquiries are Admin-only.
- **No cookies.** FastAPI accepts no cookie-authenticated request and sets no cookie. CSRF is the BFF's responsibility for its own same-origin forms.

### Endpoint catalogue

All paths and methods below exist in [`docs/openapi.yaml`](openapi.yaml). The table is grouped by contract tag. “Editor/Admin” means either role with `aal2`; “Admin” means the Admin role with `aal2`.

#### Health

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/health` | None | Liveness: the process is up. |
| GET | `/health/ready` | None | Readiness: runs `SELECT 1` through the application session; `503 dependency_unavailable` when the database is unavailable. |

#### Auth

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/auth/invites/{token}` | None | Validate an app-managed invite and return its name, email, role and expiry. Unknown is `404`; expired or revoked is `410`. |
| POST | `/api/v1/auth/invites/accept` | None | Accept an invite with a token and password; creates the confirmed Supabase user and the `public.users` profile. |
| POST | `/api/v1/auth/session` | Bearer JWT | Register a successful BFF sign-in, sync the verified email, initialise or refresh `last_seen_at`, and audit `auth.sign_in`. |
| GET | `/api/v1/auth/me` | Bearer JWT | Return the current staff profile and session summary, refreshing `last_seen_at`. |
| POST | `/api/v1/auth/audit` | `X-BFF-Secret` | Record a BFF-only auth event: failed sign-in, sign-out or self-service password reset. |

#### Public content

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/public/site` | None | Published site settings, contact and company details, footer and legal links and SEO defaults; `404` when unpublished. |
| GET | `/api/v1/public/landing` | None | Published landing sections, services, featured projects, proof, testimonials, logos and FAQs. |
| GET | `/api/v1/public/legal/{key}` | None | Published, approved legal page for `privacy`, `cookies`, `terms` or `accessibility`. |

#### Public enquiries

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| POST | `/api/v1/public/enquiries` | None | Validate and store an enquiry, enqueue the visitor confirmation and internal alert, and return `201 received`. |

#### Admin content

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/content/{collection}` | Editor/Admin | List content items with `status`, `q`, `category_id` and `kind` filters where the collection supports them, using keyset pagination in the collection's declared admin order; invalid cursors return `422 validation_error` on `cursor`. |
| POST | `/api/v1/admin/content/{collection}` | Editor/Admin | Create an identity and its first draft; rejected for fixed collections. |
| POST | `/api/v1/admin/content/{collection}/order` | Admin | Set the published order for an ordered collection in one transaction. |
| GET | `/api/v1/admin/content/{collection}/{id}` | Editor/Admin | Read an item with its draft, published version and version summary. |
| DELETE | `/api/v1/admin/content/{collection}/{id}` | Editor/Admin | Admin soft-deletes any currently unpublished non-fixed item; Editor soft-deletes only their own draft that is not currently published (including after Admin unpublish). Fixed, currently published or in-review items refuse with `409 invalid_state`; another owner or null creator refuses with `403 forbidden`. |
| PUT | `/api/v1/admin/content/{collection}/{id}/draft` | Editor/Admin | Save a new immutable draft version; requires a matching `If-Match` or `expected_version_id`. |
| POST | `/api/v1/admin/content/{collection}/{id}/submit` | Editor/Admin | Move the current draft to `in_review`; an empty draft is rejected. |
| POST | `/api/v1/admin/content/{collection}/{id}/publish` | Admin | Validate the chosen version, apply its gate, swap the published pointer, audit and revalidate. |
| POST | `/api/v1/admin/content/{collection}/{id}/unpublish` | Admin | Clear the published pointer, clone the live version into a draft, audit and revalidate. |
| POST | `/api/v1/admin/content/{collection}/{id}/rollback` | Admin | Republish an older version of the same identity, subject to the collection gate. |
| GET | `/api/v1/admin/content/{collection}/{id}/versions` | Editor/Admin | List version metadata, newest first. |
| GET | `/api/v1/admin/content/{collection}/{id}/versions/{version_id}` | Editor/Admin | Read one immutable version in full. |

#### Approvals

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| POST | `/api/v1/admin/legal-pages/{id}/approve` | Admin | Clone the current legal draft, record the approver and timestamp, and require a different Admin as author. |
| POST | `/api/v1/admin/products/{id}/approve` | Admin | Clone the current product draft and record `approved_for_uk`, approver and timestamp. |
| GET | `/api/v1/admin/approvals` | Editor/Admin | List client proof approvals by project version, proof-item version or status. |
| POST | `/api/v1/admin/approvals` | Admin | Record a client approval for exactly one project version or proof-item version, with private evidence. |
| POST | `/api/v1/admin/approvals/{id}/revoke` | Admin | Revoke an approval; the public item hides immediately. |

#### Media

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| POST | `/api/v1/admin/media/uploads` | Editor/Admin | Create a short-lived direct upload URL for a declared filename, MIME type, size and visibility. |
| POST | `/api/v1/admin/media` | Editor/Admin | Complete an upload with metadata; public images require alt text. |
| GET | `/api/v1/admin/media` | Editor/Admin | List live media with `q` and `visibility` filters. |
| GET | `/api/v1/admin/media/{id}` | Editor/Admin | Read one live media record; soft-deleted media is `404`. |
| PATCH | `/api/v1/admin/media/{id}` | Editor/Admin | Change alt text, visibility and technical metadata; private evidence cannot become public. |
| DELETE | `/api/v1/admin/media/{id}` | Editor/Admin | Admin soft-deletes any live unreferenced media; Editor only their own live unreferenced upload. Another or null uploader returns `403 forbidden`; referenced media returns `409 media_in_use`; missing or soft-deleted media returns `404 not_found`. |
| GET | `/api/v1/admin/media/{id}/signed-url` | Editor/Admin | Return a short-lived signed URL for private media, or the public URL for public media. |

#### Enquiries

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/enquiries` | Admin | List enquiries with `status`, `q`, `from` and `to` filters. |
| GET | `/api/v1/admin/enquiries/export` | Admin | Export matching enquiries as a UTF-8 CSV attachment; no cache. |
| GET | `/api/v1/admin/enquiries/{id}` | Admin | Read an enquiry and its notes. |
| PATCH | `/api/v1/admin/enquiries/{id}` | Admin | Change `status` or `first_replied_at`. |
| DELETE | `/api/v1/admin/enquiries/{id}` | Admin | Hard-delete an enquiry; notes and outbox rows cascade. |
| POST | `/api/v1/admin/enquiries/{id}/notes` | Admin | Append an internal note; the author comes from the session. |

#### Users

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/users` | Admin | List staff profiles without credentials or MFA secrets. |
| GET | `/api/v1/admin/users/invites` | Admin | List app-managed invites by derived status, with `q` and cursor pagination. |
| POST | `/api/v1/admin/users/invites` | Admin | Create a seven-day invite and queue the Resend email. |
| POST | `/api/v1/admin/users/invites/{id}/resend` | Admin | Rotate the token for an unexpired invite, or replace an expired invite. |
| DELETE | `/api/v1/admin/users/invites/{id}` | Admin | Revoke an unaccepted invite. |
| GET | `/api/v1/admin/users/{id}` | Admin | Read one staff profile, role, disabled state, MFA enrolment and activity. |
| PATCH | `/api/v1/admin/users/{id}` | Admin | Change `name`, `role` or `disabled`, alone or together; applies the last-Admin guard to role/disabled and session revocation on disable. |
| POST | `/api/v1/admin/users/{id}/password-reset` | Admin | Generate a Supabase recovery link, queue it through the outbox and audit it; the link is not returned. |
| POST | `/api/v1/admin/users/{id}/mfa/reset` | Admin | Remove every TOTP factor and clear `mfa_enrolled_at`; the user enrols again at next sign-in. |

#### Audit

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/audit` | Admin | Read the append-only audit log within its 12-month window. |

#### Dashboard

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/dashboard` | Editor/Admin | Read the role-gated composition of feature-owned summaries: content (seven reviewed collections, pipeline, seven-row `by_collection`, 50-item `review_queue`), Approval records and Media for every staff member, plus Enquiries, staff, activity (`window_days`, 1–365, default 30) and recent activity for Admins only (JSON `null` for Editors, with no Admin-only query). The dashboard service only selects allowed summary interfaces and assembles the response; each owning feature module owns its summary query, rules and model. Never enquiry contents or contacts, Media storage keys or URLs, or audit changes, IP addresses or user agents. |

#### Preview

| Method | Path | Auth or role | Purpose |
|---|---|---|---|
| GET | `/api/v1/admin/preview/{collection}/{id}` | Editor/Admin | Read a draft render for authenticated preview; `no-store` and `noindex`. There is no public share token. |

The catalogue has 53 operations across the groups above. The public business routes are the two health routes, the three public content reads and the enquiry POST. Invite lookup and acceptance and the BFF audit event use no Bearer token but are not public content.

### curl examples

The tokens, ids and addresses below are placeholders. Never put a real Supabase token, BFF secret, database password or project key in a document, a shell history or a ticket.

Liveness:

```bash
curl -i http://localhost:8000/health
```

Published site settings:

```bash
curl -i http://localhost:8000/api/v1/public/site
```

An enquiry:

```bash
curl -i -X POST http://localhost:8000/api/v1/public/enquiries \
  -H 'Content-Type: application/json' \
  --data '{
    "name": "Alex Example",
    "email": "alex@example.co.uk",
    "company": null,
    "service_id": null,
    "message": "We need a new website.",
    "consent": true,
    "consent_notice_version_id": "<uuid-of-current-published-privacy-version>",
    "source_page": "/",
    "honeypot": "",
    "turnstile_token": "<turnstile-token>"
  }'
```

Register a successful BFF sign-in. `<placeholder-supabase-access-token>` stands for a real access token held by the BFF; it is not a secret you should paste into a shared document.

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/session \
  -H 'Authorization: Bearer <placeholder-supabase-access-token>'
```

List enquiries as an Admin with `aal2`:

```bash
curl -i 'http://localhost:8000/api/v1/admin/enquiries?limit=20' \
  -H 'Authorization: Bearer <placeholder-supabase-access-token>'
```

## 6. Authentication and staff lifecycle

Supabase Auth is the only identity provider ([ADR 0007](adr/0007-supabase-auth.md)). It owns `auth.users`, bcrypt password hashing, email confirmation, TOTP factors and session rows. The application owns `public.users`, a profile keyed by `auth.users.id` with `ON DELETE RESTRICT`. The profile holds the display name, email, role, `disabled_at`, sign-in and last-seen timestamps and `mfa_enrolled_at`; it never holds a password hash, TOTP secret or recovery code.

### The BFF boundary

- The browser posts sign-in, TOTP, invite-acceptance, password-reset and confirmation forms to the Next.js origin. The BFF performs Supabase Auth calls server-side.
- The BFF sets two host-only HttpOnly cookies (`Secure` in production, `SameSite=Lax`, `Path=/`, `__Host-` where practical): the Supabase session cookie managed by `@supabase/ssr`, and a signed admin-session cookie containing only `{sub, aal, exp}`. Raw Supabase tokens are never exposed to browser JavaScript, client components or `localStorage`, but they are held in an HttpOnly cookie rather than a separate server-side store; a dedicated store is future hardening.
- Every FastAPI call from the BFF carries `Authorization: Bearer <access token>`. FastAPI accepts no cookie and ignores `Cookie`.
- The BFF forwards `X-BFF-Secret` only on `POST /api/v1/auth/audit` and `POST /api/v1/public/enquiries`. On the enquiry route it also sends `X-Client-IP`, read from Cloudflare's `CF-Connecting-IP` at its own edge and never from a browser header; FastAPI does not read `CF-Connecting-IP`. It logs the response `X-Request-ID` with a user-visible error.
- CSRF is the BFF's responsibility for its own same-origin form posts. FastAPI has no CSRF token, header or endpoint.
- There is no `NEXT_PUBLIC_` Supabase key, no browser Supabase client and no browser database credential.

The BFF handoff, including environment values, cookie ownership, redirect routes and link redaction, is in [`docs/deployment.md`](deployment.md) §4.4.

### JWT verification

The verifier in `app/core/security.py` accepts only `ES256`. It checks the signature against Supabase JWKS, the issuer, the `authenticated` audience, expiry with 30 seconds of leeway, and the required claims `sub`, `email`, `aal`, `session_id`, `iss`, `aud`, `iat` and `exp`. It rejects anonymous Supabase users, invalid `aal` values, a missing or malformed `sub` or `session_id`, and an email without an `@`. JWKS is cached for 10 minutes; an unknown `kid` forces one refresh, rate-limited to one forced refresh every 10 seconds. A JWKS outage returns `503 dependency_unavailable`; a bad token returns `401 invalid_token`.

### Profile, role and second factor

After verification, FastAPI loads the profile by `sub`. The role comes only from `public.users.role`; it is never copied from `user_metadata` or any user-editable claim. A missing or disabled profile is `403 forbidden`. Every admin operation requires `aal2`; an `aal1` token gets `403 mfa_required`. Editors can create and edit drafts, submit review, preview, soft-delete their own drafts that are not currently published (including after an Admin unpublish), and soft-delete their own unreferenced uploads. They cannot publish, unpublish, roll back, delete another owner's content, currently published or in-review content, another or null-uploader media, reorder, approve, manage users or enquiries, or read audit.

### The 12-hour idle boundary

Supabase evaluates inactivity at refresh, and the configured seven-day timebox is effective at refresh plus up to one JWT lifetime; it is not a hard cut-off. FastAPI therefore enforces a hard idle boundary from `public.users.last_seen_at`:

- An authenticated request with no `last_seen_at` or one older than 12 hours returns `401 session_idle`.
- `POST /auth/session` initialises `last_seen_at` on first sign-in and refreshes it on later sign-ins.
- `GET /auth/me` and authenticated staff requests refresh it.
- `idle_expires_at` in the session response is `last_seen_at` plus 12 hours.
- `token_expires_at` is the JWT `exp` claim. FastAPI does not read `auth.sessions` for the session response.

### Invites

Invites are app-managed for seven days. The database stores only a SHA-256 hash of the opaque token. The invite email goes through `email_outbox` and Resend; Supabase's own invite email is not used, and `mailer_otp_exp` stays at one hour for password reset.

- Creating an invite trims the name, rejects ASCII control characters and accepts normal Unicode. An email that already has a profile returns `409 email_conflict`; a pending invite for the same email returns `409 invalid_state`.
- `GET /auth/invites/{token}` validates the invite and returns its name, email, role and expiry. An accepted invite is returned with `accepted_at` set; it cannot be accepted again. Unknown is `404`; expired or revoked is `410`.
- `POST /auth/invites/accept` calls the Supabase Admin API `POST /admin/users` with `email_confirm: true`, inserts the profile with the invite's name and role, and marks the invite accepted. If the profile insert fails, the Supabase user is removed.
- Resending an unexpired invite rotates the token and keeps the original expiry, so the seven-day window is never extended. An expired invite is revoked and replaced by a new seven-day invite. The token is never returned in a response.

### Disable, enable, last Admin and session revocation

- Disabling sets `public.users.disabled_at`, bans the Supabase user and calls `public.revoke_user_sessions(uuid)`. The function is `SECURITY DEFINER`, owned by the migration role, with `search_path` pinned to `public, pg_temp`; it deletes that user's `auth.sessions` rows and returns the count.
- Enabling removes the Supabase ban and clears `disabled_at`.
- The application calls the function; the runtime role has only `EXECUTE` on it and no `auth` table privileges.
- The last active Admin cannot be disabled, demoted or deleted. The service returns `409 last_admin`; the `protect_users` trigger is the final guard.
- Staff profiles are never deleted. `ON DELETE RESTRICT` from `public.users` to `auth.users` also blocks deleting the identity underneath.

### Display names

- An Admin can change a staff member's `public.users.name` through `PATCH /api/v1/admin/users/{id}` alone or together with `role` and `disabled`. The name is trimmed, non-empty, at most 200 characters and rejects ASCII control characters; normal Unicode is accepted. The rule is shared with invite names through `app/core/validation.py`.
- A no-op name writes no audit row. A changed name writes `user.name_change` with empty `changes` and no old or new name in `summary` or `changes`. Combined changes commit once and write separate deterministic audit rows for each changed field. The last-Admin guard applies only to `role` and `disabled`.
- `public.users.name` is the application display profile only. `POST /auth/session` still never copies `name` from `user_metadata`, and no Supabase user-metadata update is made.

### Password reset and MFA reset

Password reset for staff is a Supabase flow owned by the BFF. An Admin-initiated reset generates a Supabase recovery link, queues it through the Resend outbox and audits it, but the link is never returned in the API response. A self-service reset request is recorded through `POST /auth/audit`. An Admin can remove every TOTP factor through the Admin API; FastAPI clears `mfa_enrolled_at` and audits `auth.mfa_reset`, and the user enrols again at the next sign-in. Recovery codes are not promised in Phase 1.

### Auth audit vocabulary

| Action | Written by |
|---|---|
| `auth.sign_in` | `POST /auth/session` |
| `auth.sign_in_failed` | BFF through `POST /auth/audit` with `X-BFF-Secret` |
| `auth.sign_out` | BFF through `POST /auth/audit` |
| `auth.password_reset` | BFF through `POST /auth/audit` for self-service; Admin reset endpoint for an Admin-initiated reset |
| `auth.invite`, `auth.invite_accept` | Invite endpoints |
| `auth.mfa_enrolled` | First authenticated `aal2` request |
| `auth.mfa_reset` | Admin MFA reset |

Failed sign-ins carry a SHA-256 email hash, never the raw email. The admin audit read filters `email_hash` from its response; direct database access remains the investigation boundary. The BFF allows five failed password attempts per 15 minutes per email+IP pair, then a 15-minute backoff; Supabase's built-in limits also apply. There is no FastAPI lock table.

## 7. Public content and caching

There are three public content reads. All return published content only; drafts, soft-deleted rows, unapproved legal copy and expired approvals never appear. Every read goes through `public_site/published.py`, the published-read seam that owns the published-version joins, Approval record and Legal-page gates, public Media resolution, payload hydration and omit-and-log policy; the landing, site and legal modules are thin page projections. The public SEO object adds `default_social_image_url`, an absolute Open Graph URL derived server-side from the published media reference; it is `null` when the media is missing, private or deleted, or when `SUPABASE_URL` is unset. The admin write shape keeps `SEODefaults` with the media id only.

| Endpoint | Returns |
|---|---|
| `GET /api/v1/public/site` | The published `site` settings: company and contact details, working hours, legal company details, footer and legal-page links, the current privacy notice reference and SEO defaults. It returns `404` when the singleton is unpublished. `privacy_notice` is null until an approved privacy page is published, and the legal links contain only published, approved pages in fixed key order. |
| `GET /api/v1/public/landing` | Published page sections in fixed position order, service categories with at least one published service, up to six featured projects in published order, proof figures, testimonials, client logos and FAQs. Project and proof items require an active, unexpired approval; empty proof content and logos without live public media are omitted; unpublished sections are omitted rather than returned empty. |
| `GET /api/v1/public/legal/{key}` | The published, approved version for `privacy`, `cookies`, `terms` or `accessibility`. The body is CommonMark Markdown. An unknown key, an unpublished page, a soft-deleted page or a published pointer without staff approval returns `404`. |

### ETag and 304

The public read helper serialises the body once and derives a strong ETag from the exact bytes. A request with a matching `If-None-Match` receives `304 Not Modified` with the same ETag and `Cache-Control` and no body. The comparison is weak, accepts a comma-separated list and accepts `*`. Because the ETag follows the body, identical content keeps the same validator and any published change produces a new one.

Successful public content carries:

```text
Cache-Control: public, s-maxage=60, stale-while-revalidate=300
ETag: "<sha256-of-body>"
```

Public content errors are `no-store`, so a cached `404` cannot delay a newly published page.

### Revalidation after publishing

Publishing, unpublishing and rollback commit the database change first. The service then calls the private Next.js revalidation route:

```text
POST <NEXT_REVALIDATE_URL>
X-Revalidate-Secret: <REVALIDATE_SECRET>
Content-Type: application/json
{"collection":"...","entity_id":"...","version_id":"...","action":"publish|unpublish|rollback"}
```

When `NEXT_REVALIDATE_URL` or `REVALIDATE_SECRET` is unset, the hook is a logged no-op. A hook failure is logged and never rolls the committed change back; the 60-second cache TTL is the fallback that keeps the PRD's one-minute freshness rule. The Next.js server components are expected to fetch with a 60-second revalidate and a cache tag; the frontend team owns that side.

## 8. Enquiries and email

Enquiries are personal data. They are Admin-only after submission, are never cached, and are retained for 24 months before a hard delete.

### Submission

`POST /api/v1/public/enquiries` accepts:

```json
{
  "name": "Alex Example",
  "email": "alex@example.co.uk",
  "company": "Example Ltd",
  "service_id": "uuid-or-null",
  "message": "We need a new website.",
  "consent": true,
  "consent_notice_version_id": "uuid",
  "source_page": "/",
  "honeypot": "",
  "turnstile_token": "token"
}
```

`name`, `email`, `message`, `consent`, `consent_notice_version_id`, `source_page` and `turnstile_token` are required. `company` is optional. `service_id` is nullable so the form can record “Not sure”; when it is null the server stores the label “Not sure”. A published service id is snapshotted as `service_label`, so later content edits do not rewrite the enquiry. `name` is trimmed, must not contain ASCII control characters (including CR/LF and tabs) and accepts normal Unicode.

`consent_notice_version_id` must be the currently published privacy legal-page version. If no privacy notice is published, the response is `409 privacy_unavailable`. If the submitted version is stale, the response is `409 privacy_notice_changed` with `details.current_version_id` so the form can reload. The server stores the version label snapshot.

### Order of checks and writes

1. A filled honeypot returns the successful `201` shape without touching the database. The trap is not revealed.
2. The in-process IP limiter allows 3 submissions per 10 minutes per visitor IP from the BFF's validated `X-Client-IP`. Exceeding it is `429 rate_limited` with `Retry-After` and `RateLimit-*`. A missing or wrong BFF secret is `401 unauthorized`; a missing or invalid IP is `400 invalid_client_ip`.
3. Turnstile is verified server-side. A failed token is `400 turnstile_failed` with a generic message. An invalid or missing secret, an internal error, an outage, invalid JSON or a response that is not a JSON object is `503 dependency_unavailable` with `details.fallback_email`; unverified personal data is never accepted.
4. The per-email limiter allows 10 submissions per 24 hours per SHA-256 email hash. It starts only after Turnstile succeeds, so an attacker cannot exhaust a victim's quota with unverified submissions.
5. The privacy version and the published service are resolved. An unknown, unpublished or soft-deleted service id is `422 validation_error` on `service_id`.
6. The enquiry and both outbox rows are inserted in one transaction and committed. The visitor confirmation and internal alert are queued; no email is sent inside the request.
7. If persistence or the outbox enqueue fails, the transaction rolls back and the response is `503 dependency_unavailable` with `details.fallback_email`. The enquiry is never left stored without its outbox rows.

No IP address or user agent is stored on the enquiry. The IP counters are short-lived, in-process and never persisted.

### Outbox and worker

The outbox rows have kinds `enquiry_confirmation`, `enquiry_internal_alert`, `staff_invite` and `staff_password_reset`. The internal alert contains the visitor's name, service and an admin link, never the full message.

The email worker:

- Claims due rows with `FOR UPDATE SKIP LOCKED`.
- Marks them `processing` with a 300-second lease, so a crashed worker cannot strand them.
- Sends through Resend.
- Records a permanent failure after 5 attempts and reports the outbox id, kind and exception type to Sentry, never the recipient or body.
- Retries with exponential backoff: 60 seconds for the first retry, doubling to a 6-hour cap.
- Runs as `uv run python -m app.workers.email_worker --interval 15` or `--once` from cron. It is a separate process; the API never sends email.

Staff invite and password-reset rows contain raw links until delivery. Delivered rows are purged after 24 hours; permanently failed staff rows after seven days, the invite expiry window. Pending rows stay for the worker. Never dump outbox rows to logs, error reports or support tickets.

### Admin handling

Admin enquiries support `status` (`New`, `In progress`, `Closed`) and a manually set `first_replied_at` that cannot be before `created_at`. Lists and details are never cached. `q` is a case-insensitive contains match on name, email or company; `from` and `to` are inclusive UTC dates on `created_at`.

The CSV export has one row per matching enquiry with columns `id, created_at, name, email, company, service_label, message, source_page, consent_notice_version_label, status, first_replied_at`, newest first. It is UTF-8 with RFC 4180 quoting, `Content-Disposition: attachment` and `Cache-Control: no-store`. Cells beginning with `=`, `+`, `-`, `@`, tab or carriage return are prefixed with an apostrophe so a spreadsheet cannot execute visitor-supplied formulas. The export audits a row count only; the search term is not audited because it may contain an email address.

Hard delete removes the enquiry and cascades to notes and outbox rows. It audits `enquiry.delete` with no name, email, message or note body. The retention job hard-deletes enquiries older than 24 months and writes one `enquiry.delete` audit row per pass with `{"reason": "retention", "count": n}`.

## 9. Media and storage

Media is stored in Supabase Storage and recorded in one `media` row per object. Public site images live in `site-media`; private proof evidence lives in `proof-evidence`. The buckets are operator setup: set `file_size_limit`, `allowed_mime_types`, private-bucket policies and CORS before launch. The bucket limits are the backstop; the service checks them again on presign and completion.

`app/features/media/lifecycle.py` owns the complete operations: presign, verified completion, visibility moves with compensation, soft delete (Admin any live unreferenced media; Editor own unreferenced upload) with the ownership check before the reference map, reconciliation and repair. `app/db/media_rules.py` owns the live public/private Media predicates, live public Media checks reused by content and public reads, private-evidence and Media precondition checks used by approvals, public Media loading and database-guard error translation. `app/features/media/references.py` is the single service-side map of references to a Media row. Callers do not sequence bucket moves, compensation or repeated visibility rules themselves.

### Upload flow

1. `POST /admin/media/uploads` takes `filename`, `mime_type`, `byte_size`, `visibility` and optional `alt_text`. Public images require alt text. The server chooses the bucket from visibility, generates the object key and returns a Storage-issued upload URL and the headers the browser must send. The Supabase secret key is never returned. The upload URL expires in two hours, Supabase's fixed signed-upload window.
2. The browser uploads directly to Storage.
3. `POST /admin/media` completes the record. Completion repeats the type, size and alt-text checks, requires the bucket and object key issued for that visibility, and asks Storage for the stored object's size and type. A missing object, or a stored size or MIME type that differs from the declaration, returns `422 validation_error` and the object is removed. A duplicate `(bucket, object_key)` is `409 invalid_state`.
4. `checksum`, `width` and `height` are stored as supplied; they remain client assertions because the Storage API does not expose them. Pixel dimensions are not verified in Phase 1.

Limits:

| Visibility | Bucket | Types | Maximum |
|---|---|---|---|
| Public | `site-media` | `image/jpeg`, `image/png`, `image/webp`, `image/avif` | 10 MB; alt text required |
| Private | `proof-evidence` | `application/pdf` | 20 MB |

SVG, HTML and executable content are rejected. Public media uses its stable public URL. Private media is available only through `GET /admin/media/{id}/signed-url` after a session check; `expires_in` is 30–300 seconds and defaults to 300. `expires_at` is null for public media because its URL does not expire. Replacing an image means uploading a new object and pointing the content version at it; there is no in-place overwrite.

### Visibility changes and reconciliation

Changing visibility moves the object between buckets. The operation is direction-aware and idempotent:

- **Private to public:** copy the object to the public bucket, commit the row, then delete the private copy. A failed commit deletes the new public copy only when the row is still private. A committed declassification keeps its object.
- **Public to private:** copy to the private bucket, delete the public copy, then commit. A failed public delete removes the private copy and returns `503`. A failed commit copies the object back to public and removes the private copy only when the row is positively still public. An unknown commit outcome is never restored to public; the repair script resolves it from the row. No public object stays readable behind a private row.

If the move is interrupted, run:

```bash
uv run python -m scripts.reconcile_media_storage [--media-id <uuid>]
```

The script treats the database row as authoritative. It removes an object from the wrong bucket, restores an object that exists only in the wrong bucket, and reports `missing` with exit code 1 when neither bucket has it. It never writes the database and prints media ids and outcomes only. A missing object must be restored from the storage backup.

### Media references and deletion

Every editorial reference to media is guarded in the database. The `guard_media_reference` `BEFORE INSERT` trigger takes `FOR SHARE` on the media row and rejects a soft-deleted row for project media, proof versions, service icons, product covers, page-section payloads and the site SEO social image. Media soft deletion locks the row `FOR UPDATE` before checking references, so a deletion and a concurrent version insert serialise. Approval evidence keeps its separate triggers.

Each collection declares its Media references once (`name`, payload/stored path, version column or child reference, guard table, reference query and whether live-public validation applies at draft time). `media/references.py` derives the service-side map from those declarations plus approval evidence; `content/invariants.py` consumes the same declarations for draft validation, `public_site/published.py` consumes them for hydration, and the contract test checks the declared guard tables against the migration triggers. Existing validation scope is explicit: Projects media, Proof item media and Product covers require live public Media at draft time; Services icons, Page-section media and Site settings social images stay referential/public-read-only.

A media row referenced by an approval, a project version, a proof item, a service icon, a product cover, a page-section payload or the site SEO social image returns `409 media_in_use` and stays live. An Admin may delete any live unreferenced row, including one with a null or different uploader; an Editor may delete only their own live unreferenced upload, with another or null uploader returning `403 forbidden`. Soft delete leaves the Storage object untouched. Private evidence referenced by an approval can never become public. Audit rows for media carry the id and visibility only, not the object key, filename or alt text.

## 10. Admin content and publishing

The admin API is a generic content workflow over a collection registry. The router and invariant module do not know each collection's payload shape; each adapter declares its payload model, identity/version mapping, list order and keyset cursor key, category and Media references, publication gate, guard metadata and review metadata. `content/workflow.py` owns the complete mutation transaction sequence and uses the same declared order for order responses, `content/queries.py` is the read interface and builds list ORDER BY and keyset predicates from that declaration, and `content/records.py` holds shared record helpers; no sibling module imports private helpers. `content/invariants.py` owns payload discriminator checks, category dependencies, live public Media checks, approval gates and reference blockers, so a new collection cannot inherit silent no-op validation rules. This is why one set of routes serves nine collections.

Content summaries expose derived staff approval state and a default-publish readiness snapshot shared with publish (`can_publish`, `publish_blocked_reason`, including `invalid_stored_version`). List reads validate current draft stored versions in one adapter batch per collection, with project media loaded in one query; detail reads hydrate and validate draft and published versions and return `409 invalid_state` if either is invalid. Legal and product approval clones preserve `author_id` for `draft_author`; product drafts and unpublish clones record the acting user in `author_id`, while `staff_approval` and `draft.created_by` identify the approver after an approval clone and a later draft save reports that draft's creator. A legacy approved product row with no `author_id` reports `draft_author: null` rather than the approver.

### Lifecycle actions

| Action | Who | Effect |
|---|---|---|
| Create | Editor/Admin | Inserts an identity and version 1 draft; fixed collections reject. |
| Save draft | Editor/Admin | Inserts a new immutable version and moves `draft_version_id`; `If-Match` guards a stale save. |
| Submit review | Editor/Admin | Sets `draft_state = in_review`; an empty draft is rejected. |
| Publish | Admin | Validates the chosen stored version, applies the collection gate, swaps `published_version_id`, audits and revalidates. |
| Unpublish | Admin | Clears the published pointer, clones the formerly live version into a new draft, audits and revalidates. |
| Rollback | Admin | Republishes an older version of the same identity, subject to the same gate and approval rules. |
| Order | Admin | Updates published order for an ordered collection in one transaction. |
| Delete | Admin; owning Editor for own draft not currently published | Soft-deletes the identity and retains versions. Admin may delete any currently unpublished non-fixed item; Editor only their own `draft_state = draft` item with no published pointer (not currently published, including after Admin unpublish). Fixed, currently published or in-review items return `409 invalid_state`; non-owner/null creator returns `403 forbidden`; referenced categories return `409 category_in_use`. |

`page-sections` versions carry a payload validated by the section-key Pydantic union. The payload's `section_key` must match the identity; a mismatch is `422 validation_error`. Publishing revalidates the stored version, so an out-of-band invalid row cannot reach the published pointer and returns `409 invalid_state` with the pointer unchanged.

### Collection specifics

- `services`, `service-categories` and `faqs` are created with `POST`; the response contains the identity and its version 1 draft. A service names one category; publishing a service returns `409 invalid_state` until that category is published. A category referenced by a published service or project cannot be unpublished, and a category referenced by any service or project version cannot be deleted; both return `409 category_in_use`.
- `projects` and `proof-items` are created with `POST`; a proof item requires `kind`, which is fixed on the identity and must match the payload. Project versions carry cover and screenshot media references in order; every referenced media id must be live public media. Proof logos use a public `media_id`; private evidence stays on the approval record. Publishing or rolling back requires an active, unexpired approval for the exact version. Project media rows are immutable with their version, so rollback restores the original cover and screenshots.
- `legal-pages` has four fixed keys and cannot be created or deleted. Approval clones the current draft and records the approver and timestamp; the approver must differ from the author. A later draft or unpublish clone has no approval of its own and cannot be published.
- `products` is placeholder-only under the closed D-3 decision. It is created with `POST` and supports the same workflow, but a product version is created unapproved and unpublished and records its draft author in `author_id`. An approval clone preserves the source draft author while `approved_by_user_id` and `created_by_user_id` record the approving Admin; an unpublish clone records the acting Admin as author. Publishing or rolling back requires `approved_for_uk`, `approved_by_user_id` and `approved_at` on the exact version. There is no public product route or public payload, so an unapproved product cannot reach the site.
- `site-settings` is the singleton with key `site`; it supports draft, publish, unpublish, rollback and preview, but not create, delete or reorder. The public `/site` read reflects the published version only and returns `404` while it is unpublished.

### Audit and preview

Every draft, submit, publish, unpublish, rollback, order and delete mutation writes an audit row with version ids, version numbers and the item key or slug only. Editorial copy never reaches `summary` or `changes`.

Preview is `GET /api/v1/admin/preview/{collection}/{id}`, authenticated as Editor or Admin. It returns the draft render with `Cache-Control: no-store` and `X-Robots-Tag: noindex`. There is no public share token in Phase 1.

## 11. Configuration reference

`app/core/config.py` reads settings from the environment or a local `.env`. `.env.example` is the template; `.env` is gitignored. Supply production values from the host environment or a secret manager, never from a committed file, the browser bundle or a log line. This table contains defaults and placeholders only; no row is a credential.

| Variable | Secret | Default or shape | Local and production notes |
|---|---|---|---|
| `APP_ENV` | No | `development` | Environment label. Set the real environment name in staging and production. |
| `APP_BASE_URL` | No | `http://localhost:3000` | Public site origin used for invite links, redirects and BFF configuration. In production use the approved HTTPS site origin. |
| `DATABASE_URL` | Yes | Local Docker URL with the local password | The runtime role `leafclutch_api` in deployed environments. Used by the API, email worker and retention job. Never the `postgres` owner role. |
| `MIGRATION_DATABASE_URL` | Yes | Empty | Admin/owner URL used only by Alembic. Falls back to `DATABASE_URL` for local Docker and tests. Keep it out of the API process in deployed environments. |
| `SUPABASE_URL` | No | Empty | Project URL, for example `https://<project-ref>.supabase.co`. Must be absolute so public media URLs are absolute. |
| `SUPABASE_SECRET_KEY` | Yes | Empty | Server-side Admin API and Storage key. Never returned to the browser or the BFF. |
| `SUPABASE_JWKS_URL` | No | Empty | `https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`. |
| `SUPABASE_JWT_ISSUER` | No | Empty | `https://<project-ref>.supabase.co/auth/v1`. |
| `SUPABASE_JWT_AUDIENCE` | No | `authenticated` | Keep the Supabase audience value. |
| `BFF_SHARED_SECRET` | Yes | Empty | Shared with the BFF for `POST /auth/audit`. A missing value makes that endpoint `503`. |
| `SUPABASE_PUBLIC_BUCKET` | No | `site-media` | Public bucket name; mirror the bucket configuration. |
| `SUPABASE_PRIVATE_BUCKET` | No | `proof-evidence` | Private evidence bucket name. |
| `MEDIA_PUBLIC_MAX_BYTES` | No | `10485760` (10 MB) | Mirror the public bucket's `file_size_limit`. |
| `MEDIA_PRIVATE_MAX_BYTES` | No | `20971520` (20 MB) | Mirror the private bucket's `file_size_limit`. |
| `TURNSTILE_SECRET_KEY` | Yes | Empty | Cloudflare Turnstile server key. When empty, the enquiry path fails closed with `503 dependency_unavailable`. |
| `ENQUIRY_FALLBACK_EMAIL` | No | Empty; falls back to `EMAIL_REPLY_TO` | Returned to the visitor in `details.fallback_email` when the enquiry path is unavailable. Public by design. |
| `ENQUIRY_NOTIFY_EMAIL` | No | Empty; falls back to `EMAIL_REPLY_TO` | Internal alert mailbox. Treat it as internal configuration, not a secret. |
| `RESEND_API_KEY` | Yes | Empty | Resend sending key. The email worker exits without it. |
| `EMAIL_FROM` | No | Empty | Sending-subdomain address, for example `Leafclutch <no-reply@updates.example>`. The worker exits without it. |
| `EMAIL_REPLY_TO` | No | Empty | Reply-to mailbox, for example `hello@example.org`. |
| `NEXT_REVALIDATE_URL` | No | Empty | Private Next.js revalidation route. When unset with `REVALIDATE_SECRET`, publishing is a logged no-op. |
| `REVALIDATE_SECRET` | Yes | Empty | Shared secret for the revalidation hook. |
| `SENTRY_DSN` | Yes | Empty | Sentry project DSN. Empty is a safe no-op. |
| `SENTRY_ENVIRONMENT` | No | `development` | `development`, `staging` or `production`; must match the Sentry environment. |

The BFF environment in `.env.example` also documents two values that FastAPI does not read:

| Variable | Secret | Default or shape | Note |
|---|---|---|---|
| `SUPABASE_PUBLISHABLE_KEY` | No | Empty | BFF-only, server-side Supabase Auth key. Never prefix it `NEXT_PUBLIC_`; no browser Supabase client is shipped. |
| `API_ORIGIN` | No | Empty | FastAPI origin the BFF calls. BFF-only; not a backend runtime variable. |

There are two database URLs by design. `MIGRATION_DATABASE_URL` is the `postgres`/owner URL used by Alembic and CI; it has DDL. `DATABASE_URL` is the `leafclutch_api` runtime role used by the API, email worker and retention job; it has no DDL, no `auth` schema access and only `EXECUTE` on `public.revoke_user_sessions(uuid)` beyond its `public` DML. Supabase's pooler uses `<role>.<project-ref>` as the username for a custom role. Never point `DATABASE_URL` at `postgres`.

## 12. Local development and testing

Requirements: uv, Docker with Compose, and Python 3.13 or newer. Run these from the `Backend/` directory:

```bash
cp .env.example .env
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run pytest -q
uv run uvicorn app.main:app --reload
```

The default local database is PostgreSQL 16 in Docker. The default local URL uses the `leafclutch` user and a local password; override `DATABASE_URL` for another database. The tests use `LEAFCLUTCH_TEST_DATABASE_URL` when set and otherwise localhost, refuse any non-local host, inject a locally generated ES256 keypair and a fake Supabase Admin API, and roll their data back after each test. Never point them at Supabase, staging or production.

### Local Supabase auth stub

Supabase owns `auth.users` in deployed environments, so local Docker creates a minimal stub. A new volume loads [`docker/init/01-supabase-auth-stub.sql`](../docker/init/01-supabase-auth-stub.sql) automatically. On an existing volume run:

```bash
./scripts/bootstrap_local_auth_stub.sh
```

The stub is never applied to Supabase. The `9b7d2e4a6c1f` migration fails closed if a `public.users` row has no matching `auth.users` row.

### Migrations

There are seven revisions, in order:

| Revision | Purpose |
|---|---|
| `0e53351bd321` | Initial schema and guards. |
| `7231f6607c71` | Structural seeds: page sections, legal keys and the site-settings singleton. |
| `9b7d2e4a6c1f` | Supabase Auth profile rewrite and the `auth.users` foreign key. |
| `5f1c8a2d7b64` | Media-reference guard. |
| `b4e7c2a9d1f5` | `public.revoke_user_sessions(uuid)` and the session-revocation path. |
| `f849fbbed994` | Follow-up admin list indexes: media live created order, enquiry created order and six ordered live-order indexes. |
| `334652d7d6c9` | Product version author: nullable `product_versions.author_id` user FK; backfills unapproved rows from `created_by_user_id` and leaves approved clones `NULL`. Current head. |

Never edit an applied migration; add a new revision. Check reversibility and drift only against the local Docker database:

```bash
uv run alembic downgrade base
uv run alembic upgrade head
uv run alembic check
```

The repository `.env` may point at the development Supabase project. Keep local Alembic commands on the Docker database URL; the security review records why. The development Supabase project is at `b4e7c2a9d1f5`; the local-only `f849fbbed994` index revision and `334652d7d6c9` product-author revision have not been applied there. Never run the development seed against staging or production.

### Development demo seed

`scripts/seed_dev.py` fills the development database with a repeatable demo dataset: published site settings, the ten landing sections, categories, services with icons, two projects with active approvals, proof figures, a sample testimonial, a sample client logo, FAQs, the four legal pages, two unpublished placeholder products and one project draft in review. Every image is generated locally and visibly marked `SAMPLE`; every name, logo, figure, testimonial and company detail is placeholder text. No real client content is used.

#### Local Docker seed

With the local Docker database running, migrated to head and carrying the `auth.users` stub, populate it without touching the hosted development project:

```bash
uv run python -m scripts.seed_dev --local --yes
# Remove the seed content and restore the fixed pointers it replaced.
uv run python -m scripts.seed_dev --local --reset --yes
```

`--local` does not load `.env`. It starts from the process environment only, uses the local Docker URL unless `LEAFCLUTCH_LOCAL_SEED_DATABASE_URL` is set in the shell environment, and strips Supabase, migration, BFF, Turnstile, Resend, revalidation and Sentry settings before connecting. The guard requires `APP_ENV=development` (from the shell environment or the default), refuses a settings object that still carries a Supabase URL, key, JWKS URL or issuer, and accepts only `localhost`, `127.0.0.1` or `::1` as the database host. The database URL override is shell-only and is not read from `.env`.

The local seed reuses the first active Admin when one exists; otherwise it inserts stub rows into local `auth.users` and `public.users` for `seed.admin@leafclutch.test` (`Seed Admin`, Admin). It creates or reuses `seed.editor@leafclutch.test` (`Seed Editor`, Editor) the same way. It makes no Supabase Admin API call, stores no credential, and the stub users cannot sign in. If the auth stub table is missing it tells the operator to run `./scripts/bootstrap_local_auth_stub.sh` or recreate the Docker volume.

Sample images and PDFs are written under `Backend/.seed-media/` by default (gitignored), or under the shell environment override `LEAFCLUTCH_LOCAL_SEED_MEDIA_DIR`; no Supabase Storage call is made. The FastAPI storage adapter still resolves Media through Supabase Storage, so local seeded image and PDF URLs do not resolve through the API until Storage is configured or replaced; the database rows and public text content are seeded. `--local --reset` clears seed pointers and soft-deletes seed rows, but leaves local files and stub staff profiles, matching the append-only version and never-delete-staff rules. A repeat run while seed media rows remain live is a no-op and does not recreate deleted files; run `--local --reset` before reapplying if the media directory was removed.

#### Hosted development project seed

For the hosted development Supabase project, run without `--local`:

```bash
uv run python -m scripts.seed_dev --yes
uv run python -m scripts.seed_dev --reset --yes
```

Hosted mode reads `.env` as before. Guards: `APP_ENV` must be exactly `development`, `SUPABASE_URL` must name the dev project, and `DATABASE_URL` must be a Supabase host whose project ref matches `SUPABASE_URL`. Local PostgreSQL and any other host are refused before a write. The script never prints a database URL, key or password. `--yes` skips the interactive confirmation on a terminal; non-terminal stdin does not prompt.

The hosted seed creates or reuses an Editor at `seed.editor@leafclutch.test` through the Supabase Admin API and uses the first active Admin as the legal approver. It stops with instructions if no Admin exists. Set `SEED_EDITOR_PASSWORD` (at least 12 characters) to choose the Editor password; when unset the seed generates one and prints only a password-reset instruction, never the value.

Ids are deterministic UUIDv5 values and slugs start with `sample-`. A second run skips existing rows and uploads; it is a no-op. `--reset` touches only seed-owned identities, approvals and media. Version rows are append-only by database design, so reset hides them by clearing published pointers and soft-deleting seed identities rather than deleting history; category identities stay live but unpublished because their versions are referenced by immutable service and project versions. Approvals are hard-deleted. The seed records the fixed-identity pointers it replaces in one append-only `development.seed` audit row, and reset restores only pointers that still point at seed versions, so non-seed content is never deleted or silently republished.

### Tests and quality gates

```bash
uv run pytest -q
uv run ruff check
uv run mypy app
uv run openapi-spec-validator docs/openapi.yaml
```

The suite covers the OpenAPI and collection contracts, pointer ownership, immutable versions, approval gates, the last Admin, Supabase profile ownership, invite expiry, category and Media references, follow-up deletion ownership, indexes and keyset pagination, enquiry cascade, audit append-only and retention, seed keys and RLS, among other invariants. It uses the real local PostgreSQL database, not SQLite, and mocks Supabase, Turnstile, Resend and Sentry. The current count is 559 passing tests.

CI is defined at [`../../.github/workflows/backend-ci.yml`](../../.github/workflows/backend-ci.yml). It runs Ruff, mypy, the OpenAPI validator, the local auth stub, migrations, `alembic check` and pytest against a PostgreSQL 16 service, then a gitleaks secret scan over the full history. CI does not prove anything about a deployed environment.

The frontend team owns the Next.js client generated from `openapi.yaml`. Client generation is outside this backend contract.

## 13. Operations

### Processes

```text
api:      uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
worker:   uv run python -m app.workers.email_worker --interval 15
retention: uv run python -m app.workers.retention --once   # daily cron
migrate:  uv run alembic upgrade head   # before starting the new API version
```

The email worker polls continuously or runs `--once` from cron. The retention job is a daily `--once` job. Both are separate from the API process and use the runtime database role. The deployment is incomplete until the worker runs.

### Health and readiness

| Endpoint | Use |
|---|---|
| `GET /health` | Liveness for the uptime checker; `{"status":"ok"}`. Probe every 60 seconds from two regions. |
| `GET /health/ready` | Readiness for deploy gating and load balancing; runs `SELECT 1` with a 5-second timeout and returns `503 dependency_unavailable` on failure. Probe every five minutes. |

A database, Resend, Supabase or worker failure that does not trip the HTTP checks is caught by Sentry and the worker exit status. The production uptime monitor, alert destination and Sentry project are human setup steps.

### Sentry

`SENTRY_DSN` is optional. When it is empty, Sentry is a safe no-op. When set, the API reports unhandled exceptions with the request id, and the workers report permanent outbox failures with the outbox id, kind and exception type. `send_default_pii` is off, request bodies are never attached, local variables are off, and a `before_send` scrubber removes request headers, cookies, query strings, bodies, email addresses, bearer tokens, invite-token paths and `key=value` secrets. A handled `APIError`, a validation failure or a retry is not sent. Send one test event from staging before launch and confirm it contains no personal data.

### Backups and restore

**Status: not configured and not tested.** No staging or production project exists. The documented production policy is daily backups with at least seven days of retention, or point-in-time recovery, plus a separate copy of both Storage buckets because database backups contain Storage metadata only. The target RPO is 24 hours and the RTO is 4 hours with daily backups; PITR reduces the RPO to minutes. A restore must target staging or a temporary London project, never development, and the evidence table in `docs/deployment.md` must be filled before the step is called tested. Do not describe an environment as backed up until the dashboard shows the policy and evidence is recorded.

### Deployment and rollback

The release sequence is: run CI; confirm a recent backup before a production migration; confirm every `public.users` row has a matching `auth.users` row before `9b7d2e4a6c1f`; run `alembic upgrade head` with `MIGRATION_DATABASE_URL`; deploy the new API; wait for `/health` and `/health/ready`; run smoke checks; keep the previous release for an application rollback. Migrations are forward-only in Phase 1; fix a bad migration forward or restore from backup. Do not downgrade a production database to recreate the removed custom-auth tables. If an in-place restore brings back roles, reset the runtime role password with `scripts/create_runtime_role.sql`.

The full runbook, including the Supabase project, Auth, buckets, runtime role, RLS proof, DNS, smoke checks and evidence log, is [`docs/deployment.md`](deployment.md) §10. Nothing in it has been executed against production.

### Rate limiting and the one-worker constraint

Phase 1 runs Cloudflare edge rate-limit rules in front of exactly one API worker. FastAPI returns `429` only from the public enquiry limiter: 3 per 10 minutes per visitor IP and 10 per day per hashed email. The limiter is an in-process fixed window; counters are per process, cleared on restart and not shared. Do not run a second API worker without a durable store and a contract change. `POST /auth/audit` and admin mutations have no FastAPI rate limit; the BFF, Supabase and the edge own the surrounding controls. No enquiry IP is persisted. The visitor IP reaches FastAPI only through the BFF's `X-Client-IP`; [`adr/0010-bff-client-ip-trust.md`](adr/0010-bff-client-ip-trust.md) records why `CF-Connecting-IP` is not trusted on the origin.

### Media reconciliation

Run `uv run python -m scripts.reconcile_media_storage [--media-id <uuid>]` after a `503` on a visibility change, a process crash or a Storage incident. The row is authoritative. A missing object must be restored from the storage backup before the media row can be used again.

### Revalidation

Publishing, unpublishing and rollback call the private Next.js revalidation route after the commit when both `NEXT_REVALIDATE_URL` and `REVALIDATE_SECRET` are set. An unconfigured hook is a logged no-op; a failed hook is logged and does not undo the change. The 60-second public cache TTL is the fallback.

## 14. Security and privacy

### RLS and the database role

RLS is enabled on all 27 application tables with no anon or authenticated policies. The Supabase Data API stays off. RLS is an anonymous-access backstop, not the Admin/Editor authorisation model; the application role has `BYPASSRLS` because the service performs the authorisation checks.

The runtime role `leafclutch_api` is a login role with `BYPASSRLS`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE` and `NOREPLICATION`. It has `CONNECT` through PostgreSQL's `PUBLIC` grant, `USAGE` on `public` only, `SELECT`/`INSERT`/`UPDATE`/`DELETE` on all current and future `public` tables, `USAGE`/`SELECT` on sequences, and `EXECUTE` on `public.revoke_user_sessions(uuid)`. It has no `CREATE` on the database or either schema, no persistent DDL, no `auth` schema usage and no privilege on any `auth` table. `scripts/create_runtime_role.sql` creates and rotates it and fails closed if the grant shape is wrong or the role can read or write any `auth` table.

The `SECURITY DEFINER` session-revocation function is owned by the migration role, pins `search_path` to `public, pg_temp`, deletes one user's `auth.sessions` rows and returns the count. `EXECUTE` is revoked from `PUBLIC`, `anon`, `authenticated` and `service_role` and granted only to `leafclutch_api`.

The local RLS proof is 27/27 enabled, zero policies and anon denial. Production RLS is not verified because no production project exists. That is launch blocker H-1 in [`docs/security-review.md`](security-review.md).

### Secrets

`SUPABASE_SECRET_KEY`, `BFF_SHARED_SECRET`, `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `RESEND_API_KEY`, `TURNSTILE_SECRET_KEY`, `REVALIDATE_SECRET` and `SENTRY_DSN` are secrets. Supply them from the host environment or a secret manager, never from the repository, a browser bundle, a log line, an audit row or a support ticket. The backend stores no password hashes, TOTP secrets or encryption keys. The BFF's `SUPABASE_PUBLISHABLE_KEY` is server-only and is never prefixed `NEXT_PUBLIC_`.

### Personal data, logs and audit

Enquiries are personal data. They contain the visitor's name, email, optional company, message and consent version. They are Admin-only, never cached, never included in logs or Sentry, and hard-deleted at 24 months. Notes and outbox rows cascade with the enquiry. CSV export neutralises formula-like cells and audits a row count only.

Audit rows are append-only and retained for 12 months. `record_audit` filters sensitive keys and values before insert; the only preserved structured hash is a 64-character lowercase SHA-256 `email_hash` for failed sign-in correlation, and the admin read still hides it. Audit rows never contain enquiry contents, note bodies, raw emails, passwords, TOTP secrets, tokens or recovery codes. The admin audit read is `no-store` and `noindex`.

Application logs contain one completion line per request with the request id, method, path without a query string, status and duration. Query strings, headers, bodies, email addresses, tokens and secrets are never logged. Every invite path except the exact `/accept` route is logged as `{token}`. Run Uvicorn with `--no-access-log`; configure proxy logs to redact invite and token routes. Sentry applies the same redaction boundary.

### Accepted risks and open security work

| Risk or gap | Status and compensating control |
|---|---|
| Production security configuration does not exist (H-1) | Open launch blocker: no London project, bucket policy, Data API-off proof, backup policy or alerting. The runbook must be executed and evidence recorded. |
| API security headers and host validation rely on the proxy (L-6) | Open infrastructure step: enforce HSTS, `nosniff`, referrer policy and frame denial at the proxy. Host-header attacks are limited because URLs come from configuration. |
| Invite lookup and session reads have no FastAPI rate limit (L-7) | Accepted: invite tokens are 32 random bytes, only the hash is stored, and the BFF and Supabase limits apply. Cover the invite route with the edge rule if desired. |
| Development Supabase is in Singapore | Accepted for test data only; staging and production are London. Never copy production data into development. |
| In-process enquiry limiter and one API worker | Accepted with Turnstile, the honeypot, the hashed-email window, Cloudflare edge rules and an origin firewall. Do not scale out without a durable store. |
| Runtime role keeps `BYPASSRLS` | Accepted: no DDL, no `auth` access, only `public` DML and the revocation function. The role is rotated and kept in the secret manager. |
| No WAF or third-party penetration test | Accepted for Phase 1 with Cloudflare managed rules and the review's controls. |
| No PITR unless bought | Accepted 24-hour RPO and 4-hour RTO with daily backups; the owner accepts the risk. |
| Client-supplied checksum and pixel dimensions | Stored as assertions, not verified. Bucket size and MIME limits are the backstop. |
| Recovery codes | Not promised in Phase 1. An Admin resets TOTP factors. |

This is a code and database review, not a penetration test. The BFF is a placeholder and was reviewed only through its documented handoff. Supabase, Cloudflare, Resend, Turnstile and Sentry dashboards were not accessed.

## 15. Error codes and troubleshooting

### Contract error table

| HTTP | Code | When |
|---|---|---|
| 400 | `malformed_request` | Unparseable body or wrong content type. |
| 400 | `turnstile_failed` | The Turnstile token was missing, invalid or expired. |
| 401 | `invalid_token` | Missing, malformed, wrongly issued or expired Supabase access token. |
| 401 | `session_idle` | `last_seen_at` is absent or older than 12 hours. |
| 401 | `unauthorized` | Bad BFF shared secret or another authentication failure without a more specific code. |
| 403 | `forbidden` | Wrong role, a disabled user, or a resource the caller does not own where ownership is required (content draft creator or media uploader). |
| 403 | `mfa_required` | The caller has `aal1` but the operation requires `aal2`. |
| 404 | `not_found` | Unknown id, unpublished public content, unknown invite token, or a resource the caller may not know exists. |
| 409 | `version_conflict` | Stale draft write. |
| 409 | `invalid_state` | Submit, publish, delete or reorder from a state that does not allow it (including fixed, published or in-review deletion). |
| 409 | `approval_required` | Project, proof, legal or product publication without an active approval. |
| 409 | `approval_expired` | The approval has expired. |
| 409 | `privacy_unavailable` | The enquiry form has no published privacy notice to record. |
| 409 | `privacy_notice_changed` | The submitted privacy version is no longer current; reload it. |
| 409 | `category_in_use` | Category unpublish or delete blocked by a service or project. |
| 409 | `last_admin` | Disabling or demoting the last active Admin. |
| 409 | `media_in_use` | Deleting or exposing media that is still referenced; the media row stays live. |
| 409 | `email_conflict` | The verified JWT email already belongs to another staff profile. |
| 410 | `not_found` | The invite has expired or was revoked. |
| 422 | `validation_error` | Field validation failed; `fields` lists every error. |
| 429 | `rate_limited` | Public enquiry limiter exhausted; includes `Retry-After` and `RateLimit-*`. Only `POST /public/enquiries` returns it from FastAPI. |
| 503 | `dependency_unavailable` | Database, email enqueue or another dependency failed; the enquiry response includes `details.fallback_email`. |
| 500 | `internal_error` | Unexpected failure; the request id is the support reference. |

Public unpublished content returns `404`, not `403`, so drafts are not disclosed. An expired or revoked invite also returns `410` with the code `not_found`; the status distinguishes it from an unknown token.

### Common local failures

| Symptom | Likely cause and fix |
|---|---|
| `connection refused` on port 5432 | The Docker database is not running. Run `docker compose up -d db` and wait for the health check. |
| Migration fails because `auth.users` is missing | The local volume predates the stub. Run `./scripts/bootstrap_local_auth_stub.sh`, then retry. |
| Tests refuse to start or connect to a non-local host | `LEAFCLUTCH_TEST_DATABASE_URL` points somewhere other than localhost. Point it at the Docker database. |
| `503 dependency_unavailable` on an auth route | `SUPABASE_URL`, `SUPABASE_JWKS_URL`, `SUPABASE_JWT_ISSUER`, `SUPABASE_SECRET_KEY` or `BFF_SHARED_SECRET` is missing or wrong. Check the environment, not the token first. |
| `503 dependency_unavailable` on an enquiry | Turnstile is unconfigured or unreachable, or the database/outbox is unavailable. The response may include `details.fallback_email`. |
| Email worker exits immediately | `RESEND_API_KEY` or `EMAIL_FROM` is missing. The worker needs both. |
| `409 version_conflict` on a draft save | The draft moved since it was loaded. Reload the item and send the current `If-Match` or `expected_version_id`. |
| `401 session_idle` in local testing | `last_seen_at` is absent or older than 12 hours. Sign in again through `/auth/session`; a fresh profile needs that initialisation. |
| `403 mfa_required` on an admin route | The token is `aal1`. Complete TOTP in the BFF and retry with an `aal2` token. |
| Public content returns `404` while the admin item looks published | The item is unpublished, soft-deleted, lacks an active approval, or the legal page lacks the approver pair. Check the pointer and gate, not the route. |
| Publishing succeeds but the page is stale | `NEXT_REVALIDATE_URL` or `REVALIDATE_SECRET` is unset or the hook failed. The 60-second TTL is the fallback; check the logs. |
| `alembic check` reports drift | A model change lacks a revision, or a revision was edited. Add a new revision; never edit an applied one. |
| Local Alembic hits Supabase instead of Docker | The repository `.env` points at the development project. Override `DATABASE_URL` for the command and keep local migrations on Docker. |

## 16. Known gaps and launch checklist

The backend is complete, but the launch is not. The following are open and are not documentation gaps to be waved away.

| Gap | Current state | What closes it |
|---|---|---|
| Production and staging environments | Not provisioned | Create the London projects, host, DNS, TLS, secrets and worker; run `docs/deployment.md` §10 and fill the evidence log. |
| Development Supabase revision | At `b4e7c2a9d1f5`; code head is `334652d7d6c9` | The session-revocation function and demo seed are applied. Apply the local-only `f849fbbed994` index revision and `334652d7d6c9` product-author revision before exercising index or author checks there. |
| Production backups and restore | Not configured or tested | Enable daily backups or PITR, copy both Storage buckets, restore to staging and record the evidence. |
| BFF and frontend | Placeholder | Build the Next.js BFF, public site and admin UI; complete the end-to-end auth, invite, reset, preview and publishing flows. |
| Content and legal sign-off | Not supplied | Approve the landing copy, company details, four legal pages and consent wording; no placeholder claims. |
| Cloudflare edge rules and origin firewall | Not configured | Create and record the enquiry and API-host rate-limit rules; lock the origin to Cloudflare ranges. |
| Storage buckets | Not created | Create `site-media` and `proof-evidence` with size, MIME, private-read and CORS settings. |
| Runtime role and revocation function | Locally proven, not created in staging or production | Run `scripts/create_runtime_role.sql`, verify grants and exercise a disable. |
| Sentry and uptime alerting | Not configured | Create the projects, DSN, uptime checks and alert owner; send a test event and trigger an alert. |
| Media reconciliation against real Storage | Script exists and is locally tested | Exercise HEAD/copy/delete and the repair script against staging Storage. |
| Production RLS and Data API proof | Local only | Run the production RLS/anon checks and confirm the Data API is off. |
| Product publication | Placeholder-only by the closed D-3 decision | No product is published until management approves one for UK sale or demo. |
| WAF and penetration test | Not present | Accepted Phase 1 risk with Cloudflare controls and the security review. |
| Client checksum and pixel dimensions | Not verified | Bucket limits are the backstop; treat the values as assertions. |

Launch checklist, in order:

- [ ] CI passes on the release commit: Ruff, mypy, OpenAPI validator, `alembic check`, pytest and the secret scan.
- [ ] The London staging and production Supabase projects exist, and the Data API is off.
- [ ] Auth is configured: sign-ups off, OTP expiry 3600, minimum password 12, session inactivity 43200, timebox 604800, JWT 3600, ES256 and exact redirect URLs.
- [ ] Buckets, bucket limits, private-bucket policies and CORS are configured and verified.
- [ ] The runtime role and `public.revoke_user_sessions(uuid)` are created and verified; a disable smoke test passes.
- [ ] RLS 27/27 and anon denial are verified in staging and production.
- [ ] Daily backups or PITR are enabled, both buckets are copied, and a restore to staging is recorded.
- [ ] Sentry, uptime checks and the alert owner are configured and tested.
- [ ] Cloudflare edge rules and the origin firewall are recorded; the API runs one worker.
- [ ] The BFF end-to-end flows and the content/legal sign-off are complete.
- [ ] The evidence log in `docs/deployment.md` §10.12 is filled for staging and production.

## 17. Documentation map and glossary

| Document | Use it for |
|---|---|
| [docs/README.md](README.md) | The documentation home, audience reading paths and current status. |
| [docs/api.md](api.md) | The narrative contract and examples. |
| [docs/openapi.yaml](openapi.yaml) | The machine-readable contract. |
| [docs/schema.md](schema.md) | Tables, lifecycle, approvals, retention, RLS and the runtime role. |
| [docs/design.md](design.md) | The application design and closed/open decisions. |
| [docs/deployment.md](deployment.md) | Environments, the BFF handoff, backups, monitoring and the production runbook. |
| [docs/security-review.md](security-review.md) | Findings, fixes, accepted risks and the human verification list. |
| [docs/plan.md](plan.md) | Build slices, current position and the done log. |
| [docs/research/supabase-auth.md](research/supabase-auth.md) | The Supabase Auth research behind ADR 0007. |
| [GLOSSARY.md](../GLOSSARY.md) | The domain language. |
| [README.md](../README.md) | Setup, first Admin, workers and repository layout. |
| [AGENTS.md](../AGENTS.md) | Backend contributor and agent rules. |
| [docs/adr/](adr/) | The architecture decisions. |

Terms a reader will meet repeatedly:

- **Identity and version.** The identity is the stable content item; the version is an immutable snapshot of its data. Draft and published pointers on the identity select versions.
- **Draft and in review.** `draft` is editable; `in_review` means an Editor has submitted it for an Admin to check.
- **Published.** The public site serves the version at `published_version_id`. Editing a published item does not change the live page until a new version is published.
- **Approval record.** The written permission for a project or proof item, including who approved it, when and when it expires. It is distinct from the enquiry form's consent.
- **Proof evidence.** The private file that substantiates an approval record. It never appears in a public payload.
- **Enquiry.** A message from the public form, stored as personal data, Admin-only and retained for 24 months.
- **Legal page.** A versioned public page authored by one member of staff and approved by another.
- **Site settings.** The singleton company, contact, working-hours, footer and SEO defaults used across the public site.
- **Media.** An uploaded image or private PDF with required alt text when public, stored outside the application server.

If two documents disagree, use the source-of-truth table in [docs/README.md](README.md#how-these-documents-stay-in-step) and fix both before implementing.
