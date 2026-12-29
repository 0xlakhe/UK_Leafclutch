# Phase 1 API contract

Status: draft for review, 28 November 2026.

`Backend/docs/openapi.yaml` is the machine-readable contract. This document explains the decisions behind it: conventions, roles, endpoint catalogue, collection fields, enquiry flow and examples. `Backend/docs/schema.md` remains authoritative for the data model. If the OpenAPI and this guide disagree, fix both together before implementing; do not implement from memory.

## 1. Conventions

- Base path: `/api/v1`. Both `GET /health` (liveness) and `GET /health/ready` (database readiness) are implemented.
- Supabase project settings are listed once in `docs/deployment.md`; this document states their API effects, not a second settings inventory.
- JSON only, UTF-8, `snake_case` fields. IDs are UUID strings: application content identities use UUIDv7, while staff profile ids are Supabase `auth.users` ids. Timestamps are RFC 3339 UTC (`2026-11-28T12:00:00Z`); dates are `YYYY-MM-DD`. Slugs are lowercase hyphenated strings.
- The browser calls the Next.js origin. A server-side Next.js BFF handles Supabase sign-in, TOTP, invite acceptance, password reset and its own HttpOnly session cookie, then calls FastAPI with `Authorization: Bearer <access token>`. The frontend BFF uses server-only `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and `API_ORIGIN` plus the shared `BFF_SHARED_SECRET`; the browser never receives a Supabase key, a database credential or the backend's `SUPABASE_SECRET_KEY`. These BFF values are not backend environment variables and there is no `NEXT_PUBLIC_` Supabase key. `docs/deployment.md` §4.4 is the BFF handoff: environment, cookie ownership, Bearer pass-through, error handling, redirect routes and link redaction.
- Public endpoints return published content only. Authenticated endpoints require a valid Supabase Bearer token; admin endpoints also require `aal2` and a server-side role check. Enquiries are Admin-only.
- Auth is Supabase Auth: the BFF owns its HttpOnly session cookie; FastAPI accepts only Bearer JWTs. Supabase's session settings are recorded in `docs/deployment.md`; the configured timebox is effective at refresh plus up to one JWT lifetime, and FastAPI enforces the hard 12-hour idle boundary from `last_seen_at`.
- Requests from the BFF that record an auth event FastAPI did not observe carry `X-BFF-Secret`. The BFF also sends `X-BFF-Secret` and a validated `X-Client-IP` on `POST /public/enquiries`; no other public route accepts either header. No CSRF header or CSRF endpoint exists on FastAPI; the BFF protects its own same-origin form posts.
- Every response carries `X-Request-ID`. Logs and Sentry use it; errors return it. FastAPI writes one completion line per request with the request id, method, path without a query string, status code and duration. Bodies, query strings, headers, email addresses, tokens and secrets are never logged; `/api/v1/auth/invites/{token}` is logged as `{token}`. Unhandled errors log only the request id and exception type.
- Additive changes are preferred. A removed or renamed field, changed type, or changed auth requirement is a breaking change and needs a new version. No `Idempotency-Key` store exists in Phase 1; publish and approval are guarded by state and unique constraints, and the enquiry form disables double-submit. Add an idempotency table if duplicate enquiries appear.
- Draft writes use optimistic concurrency: when a draft exists, send `If-Match: "<draft_version_id>"` or `expected_version_id` in the body; for a first draft, omit both. A stale write returns `409 version_conflict`.

## 2. Auth and roles

### 2.1 Staff auth flow

1. An Admin invites a staff member by email, name and role. FastAPI creates an app-managed invite with a hashed token that expires within 7 days and queues the email in `email_outbox` (Resend). Supabase's invite email is not used.
2. `GET /auth/invites/{token}` validates the invite and returns the name, email, role and expiry.
3. `POST /auth/invites/accept` takes the token and a password, creates a confirmed Supabase user through the Admin API, inserts the `public.users` profile with the invite's name and role, and marks the invite accepted.
4. The BFF signs the user in through Supabase, forces TOTP enrolment when no factor exists, verifies `aal2`, and only then calls `POST /auth/session` with the Bearer token.
5. Later sign-ins happen entirely in the BFF: Supabase password sign-in, TOTP verification, then `POST /auth/session` to register the sign-in and load the profile. FastAPI never sees the password or TOTP code.
6. Password reset is a Supabase email flow owned by the BFF; `mailer_otp_exp` stays at one hour. An Admin-initiated reset generates a Supabase recovery link and queues it through the Resend outbox; factor resets use the Admin API. Both are audited.

We configure Supabase `password_min_length=12`; Supabase enforces the configured policy (its default is 6). FastAPI verifies the access token against JWKS, loads `public.users` by `sub`, rejects missing or disabled profiles, and requires `aal2` for admin operations. Recovery codes are not promised in Phase 1.

### 2.2 Role matrix

| Capability                                               | Public | Editor | Admin |
| -------------------------------------------------------- | ------ | ------ | ----- |
| Read public content                                      | Yes    | Yes    | Yes   |
| Submit an enquiry                                        | Yes    | Yes    | Yes   |
| Read admin content and preview drafts                    | No     | Yes    | Yes   |
| Create/edit drafts, submit review, upload/replace media  | No     | Yes    | Yes   |
| Publish, unpublish, rollback content                     | No     | No     | Yes   |
| Delete content                                           | No     | Own drafts not currently published | Yes   |
| Delete media                                             | No     | Own unreferenced uploads | Yes |
| Record or revoke approvals, edit legal/product approvals | No     | No     | Yes   |
| View/manage enquiries, notes, export, delete             | No     | No     | Yes   |
| Invite/change/disable users                              | No     | No     | Yes   |
| Edit site settings drafts                                | No     | Yes    | Yes   |
| Read audit log                                           | No     | No     | Yes   |

The server checks the role on every request. Hiding a button in the UI is not a permission. The last active Admin cannot be disabled or demoted; the database trigger is the final guard.

### 2.3 Session responses

`GET /auth/me` returns the profile and session summary. A missing, malformed, wrongly issued or expired JWT returns `401 invalid_token`; a valid token whose `last_seen_at` is absent or older than 12 hours returns `401 session_idle`; a missing or disabled profile returns `403 forbidden`. A signed-in Editor calling an Admin-only endpoint gets `403 forbidden`; an `aal1` token calling any admin endpoint gets `403 mfa_required`.

## 3. Error model

All errors use one shape:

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

`fields` is omitted except for validation errors. `details` is an optional object for structured, non-secret follow-up data such as the current privacy version id or the enquiry fallback email. Validation returns all field errors together. Internal details, SQL and secrets never appear.

| HTTP | Code                       | When                                                                                                           |
| ---- | -------------------------- | -------------------------------------------------------------------------------------------------------------- |
| 400  | `malformed_request`      | Unparseable body or wrong content type.                                                                        |
| 400  | `turnstile_failed`       | The Cloudflare Turnstile token was missing, invalid or expired.                                                |
| 400  | `invalid_client_ip`      | The BFF's `X-Client-IP` is missing, not an IPv4/IPv6 address, or longer than 64 characters.                    |
| 401  | `invalid_token`          | Missing, malformed, wrongly issued or expired Supabase access token.                                           |
| 401  | `session_idle`           | The profile's `last_seen_at` is absent or older than 12 hours.                                                 |
| 401  | `unauthorized`           | Bad BFF shared secret or another authentication failure without a more specific code.                          |
| 403  | `forbidden`              | Wrong role, a disabled user, or a resource the caller does not own where ownership is required (content draft creator or media uploader). |
| 403  | `mfa_required`           | The caller has `aal1` but the admin operation requires `aal2`.                                                 |
| 404  | `not_found`              | Unknown id, unpublished public content, unknown invite token, or a resource the caller may not know exists.     |
| 409  | `version_conflict`       | Stale draft write.                                                                                             |
| 409  | `invalid_state`          | Submit/publish/delete/reorder from a state that does not allow it (including fixed, currently published or in-review deletion). |
| 409  | `approval_required`      | Project, proof, legal or product publication without an active approval.                                      |
| 409  | `approval_expired`       | The approval has expired.                                                                                      |
| 409  | `privacy_unavailable`    | The enquiry form has no published privacy notice to record.                                                    |
| 409  | `privacy_notice_changed` | The submitted privacy version is no longer current; the form must reload it.                                    |
| 409  | `category_in_use`        | Category unpublish or delete blocked by a service or project.                                                  |
| 409  | `last_admin`             | Disabling or demoting the last active Admin.                                                                   |
| 409  | `media_in_use`           | Deleting or exposing media that is still referenced; the media row stays live.                                  |
| 409  | `email_conflict`         | The verified JWT email already belongs to another staff profile.                                               |
| 410  | `not_found`              | The invite has expired or was revoked.                                                                         |
| 422  | `validation_error`       | Field validation failed.                                                                                       |
| 429  | `rate_limited`           | Public enquiry limiter exhausted; includes `Retry-After` and `RateLimit-*`. Only `POST /public/enquiries` returns it from FastAPI. |
| 503  | `dependency_unavailable` | Database, email enqueue or another dependency failed; the enquiry response includes `details.fallback_email`. |
| 500  | `internal_error`         | Unexpected failure; request id only.                                                                           |

Public unpublished content returns `404`, not `403`, so drafts are not disclosed.

## 4. Endpoint catalogue

### 4.1 Health

| Method | Path              | Auth | Success                    | Notes                                        |
| ------ | ----------------- | ---- | -------------------------- | -------------------------------------------- |
| GET    | `/health`       | None | `200 {"status":"ok"}`    | Liveness.                                    |
| GET    | `/health/ready` | None | `200 {"status":"ready"}` | Checks the database with `SELECT 1`; `503 dependency_unavailable` when it is unavailable. |

### 4.2 Auth

| Method | Path                             | Auth           | Success                                             | Notes                                                           |
| ------ | -------------------------------- | -------------- | --------------------------------------------------- | --------------------------------------------------------------- |
| GET    | `/api/v1/auth/invites/{token}` | None           | `200 {id, name, email, role, expires_at, created_at}` | Validates the app-managed invite; `404` when the token is unknown, `410` when it has expired or been revoked. An accepted invite returns `200` with `accepted_at` set. |
| POST   | `/api/v1/auth/invites/accept`  | None           | `201 {user}`                                      | Token + password; creates the confirmed Supabase user and profile. `409` when already accepted or the email already has a profile, `410` when expired or revoked, `503` when the Admin API is unavailable. |
| POST   | `/api/v1/auth/session`         | Bearer         | `200 {user, session}`                             | Registers a successful BFF sign-in; updates sign-in, last-seen, profile email and first-MFA timestamps; audits `auth.sign_in`; `409 email_conflict` if the JWT email belongs to another profile. |
| GET    | `/api/v1/auth/me`              | Bearer         | `200 {user, session}`                             | Current staff profile and session summary; `401` for an invalid or idle session, `403` for an unknown/disabled profile, `503` when JWKS is unavailable. |
| POST   | `/api/v1/auth/audit`           | `X-BFF-Secret` | `202 {status:"accepted"}`                         | Records BFF-only auth events: failed sign-in, sign-out, self-service reset. `401` for a bad secret; `503` when the secret is not configured or the database is unavailable. |

The `user` shape is `{id, name, email, role, mfa_enrolled_at, last_sign_in_at, last_seen_at}`. The `session` shape is `{session_id, aal, idle_expires_at, token_expires_at}`, where `aal` is `aal1` or `aal2`. `idle_expires_at` is `last_seen_at` plus 12 hours; `token_expires_at` is the JWT exp claim. FastAPI does not read `auth.sessions` for this response. These are not credentials; the bearer token remains the only authentication material.

`POST /auth/session` treats Supabase as the source of truth for the email. When the verified JWT email differs from `public.users.email`, FastAPI updates the profile email in the same transaction and returns the synced profile. It never copies `name` or role from `user_metadata` or any user-editable claim. If another profile already owns the verified email, the unique constraint fails and the endpoint returns `409 email_conflict` without changing the profile; an Admin must resolve the duplicate. The endpoint initialises `last_seen_at` when it is absent (first sign-in after creation) and refreshes it on subsequent sign-ins.

`POST /auth/audit` accepts `{event, email_hash, user_id?, ip?, user_agent?}`. The BFF calls it for the three events FastAPI does not observe directly:

- `sign_in_failed` after a failed Supabase password sign-in; maps to `auth.sign_in_failed`.
- `sign_out` after the BFF clears the Supabase session; maps to `auth.sign_out`.
- `password_reset` when the user requests a self-service reset; maps to `auth.password_reset`.

A successful sign-in is recorded by `POST /auth/session`, not by this endpoint. An Admin-initiated password reset is recorded by the Admin endpoint. `email_hash` is the SHA-256 hex of the trimmed, lowercased email. The audit row stores the structured hash, never the raw email; the admin audit read filters `email_hash` from its response, so direct database access is the investigation boundary. The endpoint is only callable with the BFF secret; FastAPI does not rate-limit it (§5).

Failed-login throttle: the BFF allows 5 failed password attempts per 15 minutes per email+IP, then applies a 15-minute backoff/lock for that pair. Supabase's built-in sign-in and verification limits also apply. There is no FastAPI lock table; every failure is audited through `POST /auth/audit` with the email hash and optional IP/user agent. This implements PRD AD-10 without a second credential store.

Sign-in, TOTP verification, sign-out, password reset, cookie handling and CSRF protection are BFF/Supabase responsibilities. FastAPI exposes no login, MFA, logout, forgot/reset/change-password or CSRF endpoint.

### 4.3 Public content

| Method | Path                           | Auth | Success                    | Cache                                                       |
| ------ | ------------------------------ | ---- | -------------------------- | ----------------------------------------------------------- |
| GET    | `/api/v1/public/site`        | None | `200 SiteSettingsPublic` | `public, s-maxage=60, stale-while-revalidate=300` + ETag; `404` when unpublished. |
| GET    | `/api/v1/public/landing`     | None | `200 Landing`            | Same.                                                       |
| GET    | `/api/v1/public/legal/{key}` | None | `200 LegalPage`          | Same; `404` when the key is unknown, unpublished or unapproved. |

`GET /public/site` returns contact details, working hours, legal company details (incorporation registry, registration number, head office, legal form, limited-liability status, insolvency information), footer links, legal-page links, the current privacy notice reference and SEO defaults. It is the shared layout source; it contains no drafts. It returns `404 not_found` when no site settings are published, so an unpublished singleton is never rendered. `privacy_notice` is `null` when no approved privacy notice is published, and `legal_pages` contains only published, approved pages in fixed key order.

`GET /public/landing` returns the published page sections in fixed position order plus the published service categories with at least one published service, featured projects (up to six, by published order), proof figures, testimonials, client logos and FAQs. It does not duplicate contact/legal details; those live in `/public/site`. Project and proof items require an active, unexpired approval; expired, revoked and not-yet-approved records are omitted. Proof figures and testimonials with empty public content are omitted, as are logos without live public media. Unpublished sections are omitted, not returned empty.

`GET /public/legal/{key}` accepts `privacy|cookies|terms|accessibility`, returns the published, approved version, and `404`s for an unknown key, an unpublished key, a soft-deleted page or a published pointer without staff approval. `body` is Markdown (CommonMark).

The public SEO object is `PublicSEODefaults`: the admin fields plus `default_social_image_url`, a ready-to-use absolute URL derived server-side from the referenced public media. `meta_title`, `meta_description`, `default_social_image_media_id` and `default_social_image_url` are all present on `/public/site`, `/public/landing` and `/public/legal/{key}`. When the image is missing, private or soft-deleted, both `default_social_image_media_id` and `default_social_image_url` are `null`. When `SUPABASE_URL` is unset the URL is `null` rather than a relative path, because a relative value is not a valid Open Graph URL. The URL is public-only and is never accepted on an admin write; the admin shape stays `SEODefaults` with the media id only.

Public media references use:
```json
{
  "id": "uuid",
  "url": "https://...",
  "alt": "Descriptive alt text",
  "width": 1200,
  "height": 800
}
```

Only public, non-deleted media appears. Private evidence never appears in public payloads.

### 4.4 Public enquiries

| Method | Path                         | Auth | Success                       | Notes                                                                 |
| ------ | ---------------------------- | ---- | ----------------------------- | --------------------------------------------------------------------- |
| POST   | `/api/v1/public/enquiries` | BFF secret + visitor IP header | `201 {"status":"received"}` | Stores before email; outbox enqueues confirmation and internal alert. |

Only the Next.js BFF calls this route. It sends `X-BFF-Secret` (compared in constant time) and `X-Client-IP`, the visitor's canonical IPv4 or IPv6 address, which the BFF reads from Cloudflare's `CF-Connecting-IP` at its own edge. FastAPI never trusts `CF-Connecting-IP` on the browser-facing request and ignores the socket peer, which is the BFF. A missing or wrong secret is `401 unauthorized`; a missing, non-IP or over-64-character `X-Client-IP` is `400 invalid_client_ip`; an unset `BFF_SHARED_SECRET` is `503 dependency_unavailable` (fail closed). The IP is used for the limiter only and is never stored, logged, audited or put in an email.

Request:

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

Rules:

- `name`, `email`, `message`, `consent`, `consent_notice_version_id`, `source_page` and `turnstile_token` are required. `company` is optional. `service_id` is nullable so the form can record “Not sure”; when it is null the server stores the label “Not sure”. A published service id is snapshotted as `service_label`. `name` is trimmed, must not contain ASCII control characters (including CR/LF and tabs), and accepts normal Unicode names; the same rule applies to an invite name.
- `service_id` must be a published service; the server snapshots `service_label` so later changes do not rewrite the enquiry. An unknown, unpublished or soft-deleted id returns `422 validation_error` on the `service_id` field.
- `consent_notice_version_id` must be the currently published privacy legal-page version. If no privacy notice is published, return `409 privacy_unavailable`; if the submitted version is stale, return `409 privacy_notice_changed` with `details.current_version_id` so the form can reload. The server stores the version label snapshot.
- The honeypot must be empty. A filled honeypot gets a generic success response without storage; do not reveal the trap.
- Turnstile is verified server-side. A failed token returns `400 turnstile_failed` with a generic message. An invalid or missing secret, an internal error, an outage, invalid JSON or a response that is not a JSON object returns `503 dependency_unavailable` with `details.fallback_email`; unverified personal data is never accepted.
- The enquiry is committed before any email is attempted. The outbox sends a visitor confirmation and an internal alert. The internal alert contains the name, service, reference and admin link, never the full message or the raw email address.
- If persistence or the outbox enqueue fails, return `503 dependency_unavailable` with `details.fallback_email`; the enquiry and its outbox rows roll back together, so no unsent enquiry is left behind. The response remains success only when the enquiry and enqueue transaction completed.
- No IP address or user agent is stored on the enquiry. The visitor IP header is used for the short-lived in-process limiter and is never persisted.
- Enforced limits: 3 submissions per 10 minutes per visitor IP and 10 per day per hashed email. `429` includes `Retry-After` and `RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset`. The Phase 1 boundary is Cloudflare edge limiting plus exactly one API worker (decision **D-RATE-LIMIT** is closed; `docs/design.md` §10). FastAPI keeps an in-process fixed-window limiter as a backstop inside that single worker: counters are per process, cleared on restart and not shared. Do not run a second worker; scaling out requires a durable store and a contract change. The trust boundary is recorded in [`adr/0010-bff-client-ip-trust.md`](adr/0010-bff-client-ip-trust.md).

### 4.5 Admin content

All admin content routes require a session. Editors may read, create/edit drafts, submit review, preview and delete their own drafts that are not currently published. Admin-only actions are marked.

| Method | Path                                                      | Role         | Success                      | Notes                                                         |
| ------ | --------------------------------------------------------- | ------------ | ---------------------------- | ------------------------------------------------------------- |
| GET    | `/api/v1/admin/content/{collection}`                            | Editor/Admin | `200 {items, next_cursor}` | Filters: `status`, `q`, `category_id`, `kind`; keyset pagination in declared order. |
| POST   | `/api/v1/admin/content/{collection}`                            | Editor/Admin | `201 ContentItemDetail`    | Not for fixed collections. Creates identity + draft.          |
| GET    | `/api/v1/admin/content/{collection}/{id}`                       | Editor/Admin | `200 ContentItemDetail`    | Includes draft, published and version summary.                |
| PUT    | `/api/v1/admin/content/{collection}/{id}/draft`                 | Editor/Admin | `200 ContentVersion`       | New immutable version; `If-Match` or `expected_version_id` must match an existing draft, and both are omitted for a first draft. |
| POST   | `/api/v1/admin/content/{collection}/{id}/submit`                | Editor/Admin | `200 ContentItemDetail`    | Sets `in_review`; rejects an empty draft.                   |
| POST   | `/api/v1/admin/content/{collection}/{id}/publish`               | Admin        | `200 ContentItemDetail`    | Validates the stored payload, swaps the pointer, audits and revalidates. |
| POST   | `/api/v1/admin/content/{collection}/{id}/unpublish`             | Admin        | `200 ContentItemDetail`    | Clears published pointer, clones live into a draft, audits and revalidates. |
| POST   | `/api/v1/admin/content/{collection}/{id}/rollback`              | Admin        | `200 ContentItemDetail`    | Republish an older version; validates and revalidates.        |
| GET    | `/api/v1/admin/content/{collection}/{id}/versions`              | Editor/Admin | `200 {items, next_cursor}` | Version metadata, newest first.                               |
| GET    | `/api/v1/admin/content/{collection}/{id}/versions/{version_id}` | Editor/Admin | `200 ContentVersion`       | Full immutable version.                                       |
| DELETE | `/api/v1/admin/content/{collection}/{id}`                       | Editor/Admin | `204`                      | Admin: any currently unpublished non-fixed item. Editor: own draft only when not currently published (`published_version_id: null`, including after Admin unpublish). Fixed, currently published or in-review items return `409 invalid_state`; another owner or null creator returns `403 forbidden`; referenced categories return `409 category_in_use`. |
| POST   | `/api/v1/admin/content/{collection}/order`                      | Admin        | `200 {items}`              | Collection-level published order; fixed collections refuse.   |

`GET /admin/content/{collection}` uses keyset paging in the collection's declared admin order and returns an opaque `next_cursor`; the final page has `next_cursor: null`. Ordered collections (`services`, `service-categories`, `projects`, `proof-items`, `faqs`, `products`) order by `(published_sort_order, id)` ascending; `page-sections` by `(position, id)`; `legal-pages` by the fixed rank `privacy=0, cookies=1, terms=2, accessibility=3, else=4` then `id`; `site-settings` by `(settings_key, id)`. Pass `next_cursor` back unchanged as `cursor` for the same endpoint, filters and order; it is not an offset. Invalid, tampered or wrong-order cursors return `422 validation_error` with `fields.cursor`. `limit` remains 1–100 with a default of 20.

Generic item shape:

```json
{
  "id": "uuid",
  "collection": "services",
  "slug": "web-development",
  "key": null,
  "kind": null,
  "draft_state": "draft",
  "draft_version_id": "uuid",
  "published_version_id": "uuid-or-null",
  "draft": {
    "id": "uuid",
    "version_number": 3,
    "created_at": "2026-11-28T12:00:00Z",
    "created_by": {"id": "uuid", "name": "Staff name"},
    "data": {
      "collection": "services",
      "category_id": "uuid",
      "title": "Web development",
      "short_description": "Outcome-led description",
      "long_description": null,
      "icon_media_id": null
    }
  },
  "published": null,
  "approval": null,
  "created_by": {"id": "uuid", "name": "Staff name"},
  "updated_at": "2026-11-28T12:00:00Z",
  "updated_by": {"id": "uuid", "name": "Staff name"},
  "requires_staff_approval": false,
  "staff_approval": null,
  "draft_author": {"id": "uuid", "name": "Staff name"},
  "can_publish": true,
  "publish_blocked_reason": null
}
```

`created_by` is the identity creator resolved from `created_by_user_id`; it is `null` for seeded or legacy rows. It is distinct from the version authors on `draft.created_by` and `published.created_by`. An Editor may soft-delete only an item whose identity `created_by.id` matches the caller, that is not currently published (`published_version_id: null`), and whose `draft_state` is `"draft"`. This is a current-pointer rule, not an ever-published history check: an Admin unpublish clears `published_version_id` and creates a new draft clone, so the owning Editor may then delete the item. Another owner or a null creator returns `403 forbidden`; fixed collections, currently published items and items with `draft_state: "in_review"` return `409 invalid_state`; a category referenced by any service or project version returns `409 category_in_use`; missing or soft-deleted items return `404 not_found`. An Admin may delete any currently unpublished non-fixed item, including one in review or created by someone else. The database category and pointer guards remain the final backstop.

`approval` is the client approval summary for project and proof items: `{id, approved_by, approved_on, expires_on, revoked_at, active}`. It summarises the current draft version, or the published version when no draft exists; `active` uses the Europe/London civil-date rule. A version can have several historical approval rows but only one unrevoked record, so the summary prefers the unrevoked record. This field is unchanged and is always `null` for legal pages and products; it is distinct from the staff approval fields below. `published_at` is not a database column; the UI reads the published version’s creation time and the audit event for the publish moment.

#### Staff approval state and publish readiness

`requires_staff_approval` is always present and follows the declared publication gate: it is `true` for the two live staff-approval collections, `legal-pages` and `products`, and `false` for every other collection.

`staff_approval` is `{approved_by, approved_at}` for the **current draft version**, or `null` when no draft exists or the current draft is unapproved. It is never inherited from an older version or from the published version. An edit saves a new unapproved draft version, so `staff_approval` becomes `null` again and the gate re-arms. For `legal-pages`, the same legality predicate as publish applies: `approver_id` and `approved_at` must be set and `approver_id` must differ from `author_id`. For `products`, `approved_for_uk`, `approved_by_user_id` and `approved_at` must all be set. `approved_by` is the approving Admin’s `UserSummary`, resolved from `approver_id` for legal pages or `approved_by_user_id` for products. There is no expiry or revocation behaviour added to legal or product approval in Phase 1.

`draft_author` is the author of the current draft version resolved to a `UserSummary`, or `null` when no current draft exists or a legacy version has no preserved author. For `legal-pages` and `products` it is the version’s preserved `author_id`, which survives the approval clone even though that clone’s `created_by_user_id` is the approver. For collections without an approval clone it is the draft version’s `created_by_user_id`; `draft.created_by` is the version creator and can differ from `draft_author` after approval clones. For products, a new draft records the acting user as `author_id`, an approval clone preserves the source draft author, and an unpublish clone records the unpublishing Admin as `author_id`; a later product draft save creates an unapproved version whose `draft_author` is that saver. A legacy approved product row whose `author_id` is `null` reports `draft_author: null` rather than naming the approver; the approver remains reported in `staff_approval.approved_by` and the clone creator in `draft.created_by`.

`can_publish` and `publish_blocked_reason` are a snapshot of default publish readiness for the current draft: `POST /admin/content/{collection}/{id}/publish` without `version_id`. They are not a check of the caller’s role or `aal2` authorisation, and they do not describe explicit-version publish or rollback, which are evaluated against the chosen version. For an authorised caller, `can_publish` is `false` exactly when default publish would return `409`. `can_publish` is always `true` exactly when `publish_blocked_reason` is `null`; otherwise it is `false` with one of these machine-readable reasons, evaluated in this order:

1. `no_draft` — there is no current draft version.
2. `already_published` — the current draft version is the published version (`draft_version_id == published_version_id`).
3. `invalid_stored_version` — the current draft’s stored payload fails validation or payload-identity rules, so publish would return `409 invalid_state`.
4. `staff_approval_required` — the current draft of `legal-pages` or `products` lacks a valid staff approval as defined above.
5. `client_approval_required` / `client_approval_expired` — the current draft of `projects` or `proof-items` has no active client approval. Approval is active when unrevoked, `approved_on <= today` and `expires_on` is absent or `>= today` using the Europe/London civil date. `client_approval_expired` is returned when no approval is active and an unrevoked record has `expires_on < today`; absent, revoked or future-dated approvals return `client_approval_required`.
6. `category_not_published` — a category dependency is not satisfied: a service’s required category is missing; a project’s named optional category is missing or deleted; or the referenced category has no published version.

The readiness snapshot shares stored-version validation, including payload-identity rules, with publish’s `version_payload`, and shares the publication-gate and category-dependency predicates with `validate_publish`, so default-publish blockers agree with the server’s `409` outcomes. List reads validate current draft stored versions in a bounded batch: project media for all listed draft versions is loaded in one query, so no per-item query is added. Detail, preview and mutation responses hydrate the full draft and published versions and return `409 invalid_state` if a stored version is invalid; a corrupt current draft is therefore reported as `invalid_stored_version` in list summaries, while a detail read fails instead of returning a summary. A later draft edit or gate change updates the snapshot on the next read. The current draft author and approval names are hydrated from batched user and draft-version queries; list reads do not issue per-item user queries. The server remains authoritative on publish.

Approved legal draft example (`GET /api/v1/admin/content/legal-pages/{id}`):

```json
{
  "collection": "legal-pages",
  "key": "privacy",
  "draft_state": "draft",
  "requires_staff_approval": true,
  "staff_approval": {
    "approved_by": {"id": "uuid", "name": "Approving Admin"},
    "approved_at": "2026-12-15T09:41:00Z"
  },
  "draft_author": {"id": "uuid", "name": "Original Author"},
  "can_publish": true,
  "publish_blocked_reason": null
}
```

After the legal draft is edited (the gate re-arms):

```json
{
  "requires_staff_approval": true,
  "staff_approval": null,
  "draft_author": {"id": "uuid", "name": "Original Author"},
  "can_publish": false,
  "publish_blocked_reason": "staff_approval_required"
}
```

A non-legal, non-staff-gated collection with an unpublished draft is unchanged apart from the additive fields: `requires_staff_approval: false`, `staff_approval: null`, `draft_author` set to the draft author, and `can_publish` according to the blockers above (for example `category_not_published` for a service whose category is unpublished, or `no_draft` for a seeded item without a draft).

Collection rules:

| Collection             | Identity               | Create | Delete | Order            | Publish gate                                                                |
| ---------------------- | ---------------------- | ------ | ------ | ---------------- | --------------------------------------------------------------------------- |
| `page-sections`      | Fixed key, 10 seeded   | No     | No     | No (fixed order) | Published section only.                                                     |
| `services`           | Slug                   | Yes    | Soft   | Yes              | Category must be published.                                                 |
| `service-categories` | Slug                   | Yes    | Soft   | Yes              | Cannot unpublish/delete while a published service or project references it. |
| `projects`           | Slug                   | Yes    | Soft   | Yes              | Active, unexpired approval on the version.                                  |
| `proof-items`        | Kind fixed on identity | Yes    | Soft   | Yes              | Active, unexpired approval on the version.                                  |
| `faqs`               | None                   | Yes    | Soft   | Yes              | None.                                                                       |
| `legal-pages`        | Fixed key, 4 seeded    | No     | No     | No               | Approver must differ from author; approval pair required.                   |
| `products`           | Slug                   | Yes    | Soft   | Yes              | `approved_for_uk` true with approver and timestamp.                       |
| `site-settings`      | Singleton `site`     | No     | No     | No               | Published settings only.                                                    |

`requires_staff_approval` is `true` for the two staff-gated collections in this table (`legal-pages` and `products`) and `false` for all other collections. The collection descriptor in `docs/content-collections.json` declares the same approval kinds as the publication gates.

Every collection `data` object carries `collection`, the discriminator used by the OpenAPI union and the Pydantic `CollectionData` models. It must match the path; the server rejects a mismatch with `422 validation_error`.

Collection data fields (the version `data` object):

| Collection             | Fields                                                                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `page-sections`      | `payload` validated by the section-key Pydantic union.                                                                                                     |
| `services`           | `category_id`, `title`, `short_description`, `long_description`, `icon_media_id`.                                                                  |
| `service-categories` | `name`, `description`.                                                                                                                                   |
| `projects`           | `title`, `client_need`, `work_done`, `result`, `technologies`, `service_category_id`, `media` (`[{media_id, role, sort_order}]`, role `cover` or `screenshot`). |
| `proof-items`        | `media_id`, `payload` validated by the kind union. `kind` is on the identity and immutable.                                                            |
| `faqs`               | `question`, `answer`.                                                                                                                                    |
| `legal-pages`        | `title`, `body` (Markdown), `effective_on`. Author comes from the session; approver fields come from the approve action.                               |
| `products`           | `name`, `summary`, `description`, `cover_media_id`; author comes from the session; approval fields are read-only and set by the approve action.     |
| `site-settings`      | Company/contact/legal fields, `working_hours`, `footer_links`, `seo_defaults` as in `schema.md`.                                                     |

Fixed collections (`page-sections`, `legal-pages`, `site-settings`) are seeded identities. `POST` is rejected by the create model with `422 validation_error`; `DELETE` and `/order` return `409 invalid_state` for both roles. `legal-pages` cannot be deleted because the four keys are legal obligations. `page-sections`, `services`, `service-categories`, `projects`, `proof-items`, `faqs`, `legal-pages`, `products` and `site-settings` are registered.

`page-sections` and the P4.3–P4.6 collections are implemented. A page section's version `payload` uses the `SectionPayload` union: the ten fixed keys, strict fields and a payload `section_key` that must match the identity. Saving a draft validates the payload; publishing validates the stored version again, so an out-of-band invalid row cannot reach the published pointer. A payload whose key does not match the section is rejected with `422 validation_error`, and an invalid stored version at publish time returns `409 invalid_state` with the pointer unchanged.

`services`, `service-categories` and `faqs` are created with `POST`; the response contains the new identity and its version 1 draft. Their `/order` action sets the collection-level published order in one transaction and returns the collection in the new order. A service version names one category; publishing a service returns `409 invalid_state` until that category is published. A category referenced by a published service or project cannot be unpublished, and a category referenced by any service or project version cannot be deleted; both return `409 category_in_use`. The database guards are the final backstop.

`projects` and `proof-items` are created with `POST`; a proof item requires `kind`, which is fixed on the identity and must match the validated payload. Project versions carry cover and screenshot media references in order, and every referenced media id must be live public media; proof logos use a public `media_id`, while private evidence stays on the approval record. Both collections support draft, submit, publish, unpublish, rollback, versions, collection order, soft delete and preview. Publishing or rolling back validates the stored version and requires an active, unexpired approval for that exact version: no approval or a revoked record returns `409 approval_required`, and an unrevoked record whose `expires_on` has passed returns `409 approval_expired`. A project that names a service category can only be published while that category has a published version; otherwise publication returns `409 invalid_state`. Expiry never rewrites the published pointer; public reads hide the item. Project media rows are immutable with their version, so rollback restores the original cover and screenshots.

`products` is placeholder-only under decision D-3. It is created with `POST` and supports draft, submit, publish, unpublish, rollback, versions, collection order, soft delete and preview, with the same immutable-version workflow. A product version is created unapproved and unpublished and records its draft author in `author_id`; `cover_media_id` must be live public media. An approval clone preserves the source draft author while recording the approving Admin, and an unpublish clone records the unpublishing Admin as author. Publishing or rolling back requires `approved_for_uk` with an approver and timestamp on the exact chosen version, recorded by §4.6, and returns `409 approval_required` otherwise; the database publication trigger is the backstop. No public product route or public payload exists, so an unapproved product cannot reach the site.

`site-settings` is the seeded singleton with key `site`; it supports draft, publish, unpublish, rollback, versions and preview, but not create, delete or reorder. The public `/site` read reflects the published version only and returns `404` while the singleton is unpublished. `legal-pages` is the four fixed keys; its approval action is described in §4.6.

Every draft, submit, publish, unpublish, rollback, order and delete mutation writes an audit row with version ids, version numbers and the item key or slug only. Editorial copy never reaches `summary` or `changes`; delete keeps the version history and records the item key only.

### 4.6 Staff approval of legal pages and products

| Method | Path                                       | Role  | Success                   | Notes                                                                                                                                           |
| ------ | ------------------------------------------ | ----- | ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/api/v1/admin/legal-pages/{id}/approve` | Admin | `200 ContentItemDetail` | Body `{version_id}`. Creates a new version cloned from that draft with `approver_id` and `approved_at`; approver must differ from author. |
| POST   | `/api/v1/admin/products/{id}/approve`    | Admin | `200 ContentItemDetail` | Body `{version_id}`. Creates a new version with `approved_for_uk`, `approved_by_user_id`, `approved_at` and preserved `author_id`.             |

Approval never mutates an immutable version. The approve action clones the chosen draft, records the approval fields on the clone, points the draft at the clone, and returns it. Publish then applies the normal gate. A legal approval is bound to that clone: a later draft, an unpublish clone or a rollback target without its own approval cannot be published and returns `409 approval_required`. Phase 1 legal approval has no expiry or revocation field; the approver pair on the immutable version is the active approval. An approver who is the version author is rejected with `409 invalid_state`, and only the current draft can be approved. A product approval follows the same clone pattern, preserves the source draft’s `author_id`, and records `approved_for_uk`, `approved_by_user_id` and `approved_at`; there is no author-differ rule and no expiry in Phase 1. Publishing a product without that approved clone returns `409 approval_required`.

The returned `ContentItemDetail`, content lists and preview reads expose the current staff approval state through `requires_staff_approval`, `staff_approval` and `draft_author` as described in §4.5. A legal or product approval clone reports the original author in `draft_author` and the approving Admin in `staff_approval.approved_by`; its `draft.created_by` is the approver. A later product draft edit or unpublish clone reports the acting user in `draft_author`; a legacy approved product row with `author_id: null` reports `draft_author: null` rather than the approver. An approved legal or product current draft reports `can_publish: true` unless it is already published or blocked by stored-version validation or another applicable gate. A later draft edit creates a new unapproved version: `staff_approval` becomes `null` and `publish_blocked_reason` becomes `staff_approval_required`.

### 4.7 Client proof approvals

| Method | Path                                    | Role         | Success                      | Notes                                                                                        |
| ------ | --------------------------------------- | ------------ | ---------------------------- | -------------------------------------------------------------------------------------------- |
| GET    | `/api/v1/admin/approvals`             | Editor/Admin | `200 {items, next_cursor}` | Filters: `project_version_id`, `proof_item_version_id`, `status=active\|expired\|revoked`. |
| POST   | `/api/v1/admin/approvals`             | Admin        | `201 Approval`             | Exactly one of the two version ids; private evidence media; one active approval per version. |
| POST   | `/api/v1/admin/approvals/{id}/revoke` | Admin        | `200 Approval`             | Sets `revoked_at`; the public item hides immediately.                                      |

Request:

```json
{
  "project_version_id": "uuid-or-null",
  "proof_item_version_id": "uuid-or-null",
  "approved_by": "Client contact name",
  "approved_on": "2026-11-28",
  "expires_on": "2027-11-28",
  "evidence_media_id": "uuid"
}
```

`expires_on` may be null when the permission has no expiry. `approved_on` cannot be after `expires_on`. Exactly one version id is required; an unknown version returns `404 not_found`. Evidence must be live private media; a public or deleted file returns `422`. `approved_by` is the client representative’s name and is returned only on the approval record; audit rows, logs and public payloads never contain it.

One version has at most one unrevoked approval. Recording a replacement for the same version revokes the prior unrevoked row in the same transaction, writes `approval.revoke` with `changes.reason = "superseded"`, then inserts the new row and writes `approval.record`. A future `approved_on` is stored but is not active until that Europe/London date; publishing it returns `409 approval_required`. `active` is computed on every read, so an expired record remains in the list with `active: false` while the public read hides the item. Revoking writes `approval.revoke` and hides the public item on the next read. Audit rows carry version ids, dates and the evidence media id only, never the contact name or an object key.

### 4.8 Admin media

| Method | Path                                    | Role         | Success                                                               | Notes                                                               |
| ------ | --------------------------------------- | ------------ | --------------------------------------------------------------------- | ------------------------------------------------------------------- |
| POST   | `/api/v1/admin/media/uploads`         | Editor/Admin | `201 {bucket, object_key, upload_url, method, headers, expires_at}` | Generates a short-lived direct upload to Supabase Storage.          |
| POST   | `/api/v1/admin/media`                 | Editor/Admin | `201 Media`                                                         | Completes the upload with metadata; public images require alt text. |
| GET    | `/api/v1/admin/media`                 | Editor/Admin | `200 {items, next_cursor}`                                          | Filters `q`, `visibility`.                                      |
| GET    | `/api/v1/admin/media/{id}`            | Editor/Admin | `200 Media`                                                         | Live media only; soft-deleted media returns `404`.                  |
| PATCH  | `/api/v1/admin/media/{id}`            | Editor/Admin | `200 Media`                                                         | Alt text and visibility; private evidence cannot become public.     |
| DELETE | `/api/v1/admin/media/{id}`            | Editor/Admin | `204`                                                               | Soft delete; Admin any live unreferenced media, Editor own upload only. Another/null uploader `403 forbidden`; referenced `409 media_in_use`; missing/deleted `404 not_found`. |
| GET    | `/api/v1/admin/media/{id}/signed-url` | Editor/Admin | `200 {url, expires_at}`                                             | Private media gets a short-lived signed URL; public media gets its public URL. |

Upload request: `{filename, mime_type, byte_size, visibility, alt_text?}`. `alt_text` is required when `visibility` is `public`; private evidence may omit it. The server chooses the bucket from the visibility (`site-media` for public, `proof-evidence` for private), generates the object key, and returns only a Storage-issued upload URL and the headers the browser must send. The Supabase secret key is never returned. The upload URL expires in two hours, which is Supabase's fixed signed-upload window.

Completion repeats the type, size and alt-text checks, then requires the bucket and object key issued for that visibility. It also asks Storage for the stored object's size and type: a missing object, or a stored size or MIME type that differs from the declaration, returns `422 validation_error` and the object is removed. `checksum`, `width` and `height` are stored as supplied; the bucket's `file_size_limit` and `allowed_mime_types` are the operator backstop. A duplicate `(bucket, object_key)` returns `409 invalid_state`. Public media uses its public URL. Private proof evidence is available only through the signed URL endpoint after a session check.

PATCH changes `alt_text`, `visibility` and the technical metadata `original_filename`, `width` and `height`; `width` and `height` accept `null` to clear them. A visibility change copies the object to the matching bucket, commits the row, and removes the old copy. Private-to-public copies, commits, then deletes the private source; public-to-private copies, deletes the public source, then commits, so no public object stays readable behind a private row. A Storage failure returns `503 dependency_unavailable` and the service compensates; a failed commit is compensated too, and a retry is idempotent. A crash in the residual window is repaired by `uv run python -m scripts.reconcile_media_storage`, which treats the row as authoritative (see `docs/schema.md`). Private media referenced by an approval is never made public: the request returns `409 media_in_use`, and the database trigger remains the final guard. A non-image private object returns `409 invalid_state` if public visibility is requested; a public image must keep non-blank alt text. Signed URLs accept `expires_in` from 30 to 300 seconds (default 300); `expires_at` is `null` for public media because its URL does not expire.

`GET /admin/media` lists live media newest first with an opaque `next_cursor`; `q` matches the original filename or alt text, and `visibility` filters `public` or `private`. Soft-deleted media is never listed and `GET /admin/media/{id}` returns `404 not_found` for it. `DELETE /admin/media/{id}` accepts Editor/Admin and soft-deletes a live unreferenced row. An Admin may delete any live unreferenced media, including a row with a null or different uploader; an Editor may delete only a row whose `uploader_user_id` matches the caller. Another uploader or a null uploader returns `403 forbidden`, and missing or already soft-deleted rows return `404 not_found`. Media referenced by an approval, a project version, a proof item, a service icon, a product cover, a page-section payload or the site SEO social image returns `409 media_in_use` and stays live. The delete locks the media row `FOR UPDATE` and leaves the Storage object untouched; every reference insert takes `FOR SHARE` in a database trigger and rejects a deleted row, so a concurrent version create cannot slip in after the check. Audit rows for media carry the id and visibility only, never the object key, filename or alt text.

Upload limits (initial, configurable):

- Public images: `image/jpeg`, `image/png`, `image/webp` or `image/avif`, up to 10 MB; alt text required.
- Private evidence: `application/pdf`, up to 20 MB.
- SVG, HTML and executable content are rejected. Limits are checked on the upload request and again on completion.
- Storage failures return `503 dependency_unavailable`. The bucket's own size and MIME limits are the enforcement backstop: the signed upload URL does not carry a size limit, so Supabase Storage must be configured with the same 10 MB and 20 MB caps.
- Replace means upload a new media object and point the content version at it; there is no in-place overwrite. Delete the old object once nothing references it.

### 4.9 Admin enquiries

| Method | Path                                   | Role  | Success                      | Notes                                                         |
| ------ | -------------------------------------- | ----- | ---------------------------- | ------------------------------------------------------------- |
| GET    | `/api/v1/admin/enquiries`            | Admin | `200 {items, next_cursor}` | Filters `status`, `q`, `from`, `to`.                  |
| GET    | `/api/v1/admin/enquiries/{id}`       | Admin | `200 EnquiryDetail`        | Includes notes.                                               |
| PATCH  | `/api/v1/admin/enquiries/{id}`       | Admin | `200 EnquiryDetail`        | `status`, `first_replied_at`.                             |
| POST   | `/api/v1/admin/enquiries/{id}/notes` | Admin | `201 EnquiryNote`          | Append-only internal note; author from the session.           |
| GET    | `/api/v1/admin/enquiries/export`     | Admin | `200 text/csv`             | Same filters; no cache.                                       |
| DELETE | `/api/v1/admin/enquiries/{id}`       | Admin | `204`                      | Hard delete; notes and outbox rows cascade; audit entry only. |

Enquiries are personal data. The list and detail responses are never cached. `q` is a case-insensitive contains match on name, email or company; `from` and `to` are inclusive UTC dates on `created_at`. `first_replied_at` is set manually and must not be before `created_at`. Export and delete are audited without copying message contents into the audit row.

The CSV export has one row per matching enquiry with the columns `id, created_at, name, email, company, service_label, message, source_page, consent_notice_version_label, status, first_replied_at`, newest first. It uses UTF-8, RFC 4180 quoting, `Content-Disposition: attachment` and `Cache-Control: no-store`. Cells beginning with `=`, `+`, `-` or `@` are prefixed with an apostrophe so a spreadsheet cannot execute visitor-supplied formulas. The export writes `enquiry.export` with a row count only; the search term is not audited because it may contain an email address.

Hard delete permanently removes the enquiry and cascades to its notes and outbox rows; it writes `enquiry.delete` with no name, email, message or note body. A separate CLI job hard-deletes enquiries older than 24 months and writes one `enquiry.delete` audit row per pass with `{"reason": "retention", "count": n}`.

### 4.10 Admin users

All routes require a Bearer token, `aal2` and the Admin role.

| Method | Path                                        | Success                      | Notes                                                                  |
| ------ | ------------------------------------------- | ---------------------------- | ---------------------------------------------------------------------- |
| GET    | `/api/v1/admin/users`                     | `200 {items, next_cursor}` | Profiles only; no password, TOTP secret or token fields.               |
| GET    | `/api/v1/admin/users/invites`             | `200 InviteList`           | App-managed invites; `status` is `pending`, `accepted`, `expired` or `revoked` (default `pending`); `q` matches name or email; cursor pagination. Never returns the token hash. |
| GET    | `/api/v1/admin/users/{id}`                | `200 AdminUser`            | Role, disabled state, MFA enrolment, last sign-in and last seen.       |
| POST   | `/api/v1/admin/users/invites`             | `201 Invite`               | `{email, name, role}`; creates the 7-day app-managed invite and queues the Resend email; `409` for an active profile. |
| POST   | `/api/v1/admin/users/invites/{id}/resend` | `202`                      | Re-sends an unexpired invite; an expired invite is revoked and replaced. |
| DELETE | `/api/v1/admin/users/invites/{id}`        | `204`                      | Revokes an unaccepted invite.                                          |
| PATCH  | `/api/v1/admin/users/{id}`                | `200 AdminUser`            | `name`, `role`, `disabled` (any supplied combination); last-Admin guard applies to role/disabled. Disabling bans the Supabase user and revokes their sessions through `public.revoke_user_sessions`. Enabling reverses the ban. |
| POST   | `/api/v1/admin/users/{id}/password-reset` | `202`                      | Generates a Supabase recovery link, queues it through the outbox and audits it; no link in the response. No delete endpoint. |
| POST   | `/api/v1/admin/users/{id}/mfa/reset`      | `202`                      | Removes every TOTP factor through the Admin API and clears `mfa_enrolled_at`; the user enrols again at next sign-in. Audited. |

`AdminUser` is `{id, name, email, role, mfa_enrolled_at, last_sign_in_at, last_seen_at, disabled_at, created_at, updated_at}`. Removing a factor or banning a Supabase user never deletes the `public.users` profile.

`PATCH /admin/users/{id}` accepts any non-empty combination of `name`, `role` and `disabled`. `name` is trimmed, must be 1–200 characters and rejects ASCII control characters (including CR/LF and tabs); normal Unicode is accepted. A no-op value writes no audit row. A changed name writes `user.name_change` with `changes: {}` and the generic summary “Staff display name changed.”; neither the old nor the new name is written to audit `summary` or `changes`. The last-Admin guard applies only to `role` and `disabled`, so a name-only change to the last active Admin succeeds. Multiple changed fields commit in one transaction and write separate deterministic audit rows for each changed field.

`InviteList` items are `{id, email, name, role, expires_at, created_at, invited_by}`; `invited_by` is `{id, name}` or null. The token hash is never returned. The server derives one status per invite: `accepted` if `accepted_at` is set; otherwise `revoked` if `revoked_at` is set; otherwise `expired` if `expires_at <= now()`; otherwise `pending`. The `status` filter selects that derived status, `q` is a case-insensitive contains match on name or email, and the default is `pending`. Results are newest first by `created_at, id`. Creating an invite trims `name`, rejects ASCII control characters and accepts normal Unicode; an invalid name returns `422 validation_error`. Creating an invite for an email that already has a profile returns `409 email_conflict`; one that already has a pending invite returns `409 invalid_state`.

Resending an unexpired invite rotates its token (only the hash is stored) and keeps its original expiry, so the seven-day window is never extended. An expired invite is revoked and replaced by a new seven-day invite. Both paths queue a fresh Resend message and audit `auth.invite`, and neither returns the token.

### 4.11 Admin dashboard

| Method | Path                       | Role         | Success                | Notes                                                                                                                                          |
| ------ | -------------------------- | ------------ | ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| GET    | `/api/v1/admin/dashboard` | Editor/Admin | `200 DashboardSummary` | One aggregate overview read. Query `window_days` is an integer from 1 to 365 (default 30) and applies only to `activity`. `no-store`, `noindex`, `X-Request-ID`. |

`GET /api/v1/admin/dashboard` requires `aal2` and a staff role through `require_staff`: a verified Supabase Bearer JWT via JWKS, `public.users` loaded by `sub`, disabled profiles rejected, the 12-hour idle check, `aal2`, and role `Admin` or `Editor` from `public.users` only. No query parameter or header changes the role. An invalid or missing token is `401 invalid_token`, an idle session is `401 session_idle`, and an `aal1` token is `403 mfa_required`. `window_days` outside 1–365 returns `422 validation_error` with a `window_days` field error.

The top-level response is `{generated_at, window_days, content, approvals, media, enquiries, staff, activity, recent_activity}`. `generated_at` is UTC ISO-8601 with `Z`; `window_days` echoes the validated query value. All models are Pydantic `extra="forbid"` with `snake_case` fields. An Admin receives every block. An Editor receives `content`, `approvals` and `media`, with `enquiries`, `staff`, `activity` and `recent_activity` present as JSON `null`; the service runs no Admin-only query for an Editor, so the nulls are a server-side guarantee, not filtering. Responses carry `Cache-Control: no-store`, `X-Robots-Tag: noindex` and `X-Request-ID`.

`content` is `{pipeline, by_collection, review_queue}` over the seven reviewed collections: `page-sections`, `services`, `service-categories`, `projects`, `proof-items`, `faqs` and `legal-pages`. `products` and `site-settings` are excluded, and every count excludes rows with `deleted_at IS NOT NULL`.

- `pipeline` is `{draft, in_review, unpublished_changes, published, total}` with exclusive buckets: `draft` is `published_version_id IS NULL AND draft_state = 'draft'`; `in_review` is `published_version_id IS NULL AND draft_state = 'in_review'`; `unpublished_changes` is `published_version_id IS NOT NULL AND draft_version_id IS DISTINCT FROM published_version_id`; `published` is `published_version_id IS NOT NULL AND draft_version_id IS NOT DISTINCT FROM published_version_id`; `total` is their sum. Non-published is `draft + in_review + unpublished_changes` (not the published bucket).
- `by_collection` is always seven zero-filled rows in this exact order: `page-sections`, `services`, `service-categories`, `projects`, `proof-items`, `faqs`, `legal-pages`. Each row is `{collection, total, to_review}`: `total` is non-deleted records in the collection and `to_review` is non-published records in the collection. Collection labels, section grouping and admin links are presentation concerns owned by the UI.
- `review_queue` is `{total, items}`. `total` is the full non-published count across the seven collections, not capped. `items` is the newest 50 non-published records ordered by identity `updated_at DESC, id DESC`. Each item is `{id, title, collection, status, owner, updated_at}`: `collection` is the database collection key, `status` is identity `draft_state` (`draft` or `in_review`), `owner` is `users.name` resolved from identity `updated_by_user_id` or `null` when absent, and `updated_at` is identity `updated_at` in ISO-8601 UTC. Titles resolve from `draft_version_id`, falling back to `published_version_id`: page-sections return the raw `section_key`; proof-items return the raw `kind`; services use `service_versions.title`; service-categories use `service_category_versions.name`; projects use `project_versions.title`; faqs use `faq_versions.question`; legal-pages use `legal_page_versions.title`. When both version pointers are null, services, service-categories and projects fall back to their identity `slug`, and legal-pages fall back to `page_key` (the seeded legal-page identities have both pointers null and still appear as non-published records titled by `page_key`); faqs have no non-version identifier, so a versionless FAQ returns an empty title (the application always creates a draft FAQ version at creation). Live records with unpublished changes are included, while published-clean and soft-deleted records are excluded.

`approvals` is `{active, next_expiry, expiring, expiring_window_days}` using the Europe/London civil date (`london_today`, the same rule as the approvals API). `active` counts approvals where `revoked_at IS NULL`, `approved_on <= today`, and `expires_on IS NULL OR expires_on >= today`; future-dated approvals and revoked approvals are excluded. `next_expiry` is the minimum non-null `expires_on` over active rows, or `null` when none. `expiring_window_days` is 14. `expiring` is uncapped and contains active rows with `expires_on` from today through today + `expiring_window_days` days inclusive, ordered `days_left ASC, id ASC`; each item is `{id, record_id, record_title, record_kind, expires_on, days_left}`. `record_kind` is `Project approval` for a project version or `Proof approval` for a proof-item version; there is no `Client approval` kind. `record_id` is `project_versions.project_id` or `proof_item_versions.proof_item_id`. `record_title` is `project_versions.title` for the approved project version or the raw proof kind (`figure`, `testimonial`, `logo`) for a proof-item version; `days_left = (expires_on - london_today()).days`.

`media` is `{total, private}` over non-deleted media rows, where `private` counts those with `visibility = 'private'`.

Admin-only blocks:

- `enquiries` is `{total, new, in_progress, closed, oldest_unanswered_days}`. Counts use the status CHECK values `New`, `In progress` and `Closed`; `total` is their sum. `oldest_unanswered_days` is `floor(now - min(created_at))` in whole days over `status = 'New'` using UTC now, or `null` when there is no New enquiry. It never returns a name, email, company, service label, message or note body.
- `staff` is `{active, mfa_enrolled, pending_invites}`. `active` counts `users` rows with `disabled_at IS NULL`; `mfa_enrolled` counts active rows with `mfa_enrolled_at IS NOT NULL`. `pending_invites` is every invite with `accepted_at IS NULL`, `revoked_at IS NULL` and `expires_at > now`, ordered `created_at DESC, id DESC`, with no cap or cursor; each item is `{id, name, email, role, expires_at}`. Invite email is allowed here because it is Admin-only and matches the existing Admin invites endpoint; it is never logged or audited.
- `activity` is `{publishes, edits, contributors, last_change_at}` over `audit_log.created_at >= now - window_days days` and up to now. `publishes` counts `content.publish` and `content.rollback`; `edits` counts `content.create` and `content.draft`; `contributors` counts distinct non-null `actor_user_id` over `content.*` actions in the window; `last_change_at` is the maximum `created_at` over `content.*` actions in the window or `null` when none. `content.submit`, `content.order`, `content.unpublish` and `content.delete` do not increment `publishes` or `edits`, but they do count toward `contributors` and can set `last_change_at`.
- `recent_activity` is the latest five `audit_log` rows with `created_at >= audit_cutoff(now)` (the existing 12-month retention window), ordered `created_at DESC, id DESC`, with any action. Each item is `{id, summary, actor, created_at}`: `summary` is `audit_log.summary`, `actor` is `users.name` via `actor_user_id` or `null` when none, and `created_at` is ISO-8601 UTC. It never returns `changes`, `ip_address`, `user_agent`, message bodies or tokens.

Privacy: invite emails and audit summaries/actors appear only in Admin-only blocks and match the existing Admin invites and audit endpoints. The response never includes enquiry contents or contacts, storage keys, object paths or media URLs, or audit `changes`, IP addresses or user agents. Query results are never logged. The service executes a fixed set of aggregate queries independent of row count (one union aggregate for content counts, one joined limit-50 query per reviewed collection for the review queue merged to 50, and one query each for approvals, media, enquiries, staff counts, pending invites, activity and recent activity); Admin-only queries are skipped for Editors.

See [dashboard-endpoint.md](dashboard-endpoint.md) for the standalone field-by-field reference and illustrative Admin and Editor response bodies.

### 4.12 Admin audit

| Method | Path                    | Role  | Success                      | Notes                                                                                                  |
| ------ | ----------------------- | ----- | ---------------------------- | ------------------------------------------------------------------------------------------------------ |
| GET    | `/api/v1/admin/audit` | Admin | `200 {items, next_cursor}` | Filters `actor_id`, `entity_type`, `entity_id`, `from`, `to`; read-only; 12-month retention. |

`GET /admin/audit` requires `aal2` and the Admin role. Items are newest first by `created_at, id` and use the usual opaque cursor. `from` and `to` are inclusive UTC dates on `created_at`; `from` after `to` returns `422 validation_error`. The read is always bounded to the 12-month retention window, so a `from` earlier than the window is clamped to its start and no older row is ever returned.

Each item is `{id, actor, action, entity_type, entity_id, summary, changes, created_at}`; `actor` is `{id, name}` or null and `changes` is a JSON object. The stored `ip_address` and `user_agent` are kept for direct security investigation but are not returned by the read. `record_audit` filters `summary` and `changes` before insert: token-, secret-, email-, message- and note-shaped keys become `[Filtered]`, and email addresses, bearer tokens, non-email hashes and `key=value` secrets in text are masked. A structured `email_hash` that is exactly a 64-character lowercase SHA-256 hex digest is preserved on write for failed sign-in correlation; the admin read still filters it. Ids, roles, dates, counts and status metadata are preserved. Responses are `Cache-Control: no-store` and `X-Robots-Tag: noindex`.

Audit `action` vocabulary (append-only; new actions are additive):

| Action | When |
|---|---|
| `auth.sign_in`, `auth.sign_in_failed`, `auth.sign_out` | Staff sign-in outcomes and sign-out. Failed sign-ins carry only an email hash. |
| `auth.invite`, `auth.invite_accept`, `auth.password_reset`, `auth.mfa_enrolled`, `auth.mfa_reset` | Invite lifecycle, first `aal2` registration, password reset and TOTP factor reset. |
| `user.role_change`, `user.disable`, `user.enable` | Staff authorisation and account status. |
| `user.name_change` | Staff display name changed; metadata only, with no old or new name in `summary` or `changes`. |
| `content.create`, `content.draft`, `content.submit`, `content.publish`, `content.unpublish`, `content.rollback`, `content.delete`, `content.order` | Editorial lifecycle. |
| `approval.record`, `approval.revoke` | Client proof approval changes. |
| `legal.approve`, `product.approve` | Staff approval of legal pages and products. |
| `media.upload`, `media.update`, `media.delete` | Media changes. |
| `enquiry.status`, `enquiry.note`, `enquiry.export`, `enquiry.delete` | Enquiry handling; never the message or note body. |

The BFF writes `auth.sign_out` when it clears the Supabase session and self-service `auth.password_reset` when the user requests a reset link, both through `POST /auth/audit` with `X-BFF-Secret`. Successful sign-in is written by `POST /auth/session`; an Admin-initiated password reset is written by the admin reset endpoint.

`summary` and `changes` carry metadata only. They never contain enquiry contents, note bodies, staff display names, raw email addresses, password hashes, TOTP secrets, tokens or recovery codes.

### 4.13 Preview

| Method | Path                                        | Role         | Success                   | Notes                                                                 |
| ------ | ------------------------------------------- | ------------ | ------------------------- | --------------------------------------------------------------------- |
| GET    | `/api/v1/admin/preview/{collection}/{id}` | Editor/Admin | `200 ContentItemDetail` | Draft render; `Cache-Control: no-store`, `X-Robots-Tag: noindex`. |

Preview is authenticated. There is no public share token in Phase 1.

## 5. Caching, rate limits and headers

- Public content: ETag and `Cache-Control: public, s-maxage=60, stale-while-revalidate=300`. The ETag is derived from the exact response body, so identical content keeps the same validator and any published change produces a new one. `If-None-Match` uses weak comparison, accepts a comma-separated list or `*`, and a match returns `304` with the same ETag and cache header and no body. Error responses from the public reads are `no-store`, so a cached `404` cannot delay a newly published page.
- Admin, auth, enquiries, preview and signed URLs: `Cache-Control: no-store`; admin/preview also `X-Robots-Tag: noindex`.
- Publishing calls a private Next.js revalidate endpoint with a shared secret. The request is `POST NEXT_REVALIDATE_URL` with `X-Revalidate-Secret: REVALIDATE_SECRET` and a JSON body `{collection, entity_id, version_id, action}`, sent after the database commit for publish, unpublish and rollback. When either value is unset the call is a logged no-op; a hook failure is logged and never rolls the committed change back. The 60-second TTL is the fallback that keeps the PRD one-minute rule.
- Rate-limit boundary: Cloudflare edge rules plus exactly one API worker (D-RATE-LIMIT is closed; `docs/design.md` §10). The edge owns volumetric and per-IP abuse limits; it can return its own `429` before a request reaches FastAPI. FastAPI itself returns `429` only from the public enquiry limiter, with `Retry-After` and `RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset`. Sign-in: the BFF allows 5 failed attempts per 15 minutes per email+IP, then a 15-minute backoff/lock; Supabase's built-in limits also apply. Password reset is throttled by the BFF and Supabase. `POST /auth/audit` and admin mutations have no FastAPI rate limit; `/auth/audit` is callable only with the BFF secret and admin mutations require an `aal2` staff session. The enquiry limiter is an in-process fixed window, so its counters are per process, cleared on restart and not shared; it is a backstop inside the single worker, not a durable store. Do not add a second API worker without a durable store and a contract change.
- CORS is unnecessary because the BFF calls FastAPI server-to-server. If a direct origin is ever used, allow only the app origin; never `*`. FastAPI accepts no cookies, so credentialed CORS is never enabled.
- Security headers (CSP, HSTS, no framing, no MIME sniffing, strict referrer) belong at the Next.js/Vercel edge and the FastAPI host; the contract assumes both enforce them.

## 6. Examples

### 6.1 Sign-in

The browser posts credentials to the BFF, which calls Supabase Auth. FastAPI never sees the password or TOTP code.

```http
POST /api/v1/auth/session
Authorization: Bearer <supabase-access-token>
```

```http
200 OK
{
  "user": {
    "id": "...",
    "name": "Admin name",
    "email": "admin@example.org",
    "role": "Admin",
    "mfa_enrolled_at": "2026-11-28T11:55:00Z",
    "last_sign_in_at": "2026-11-28T12:00:00Z",
    "last_seen_at": "2026-11-28T12:00:00Z"
  },
  "session": {
    "session_id": "...",
    "aal": "aal2",
    "idle_expires_at": "2026-11-29T00:00:00Z",
    "token_expires_at": "2026-11-28T13:00:00Z"
  }
}
```

A failed password attempt is reported separately:

```http
POST /api/v1/auth/audit
X-BFF-Secret: <shared-secret>
Content-Type: application/json

{"event":"sign_in_failed","email_hash":"<sha256-hex>","ip":"203.0.113.4","user_agent":"..."}
```

```http
202 Accepted
{"status":"accepted"}
```

### 6.2 Validation error

```http
422 Unprocessable Entity
{"error":{"code":"validation_error","message":"Check the highlighted fields.","fields":{"email":"Enter a valid email address."},"request_id":"..."}}
```

### 6.3 Enquiry success and rate limit

```http
201 Created
{"status":"received"}
```

```http
429 Too Many Requests
Retry-After: 300
{"error":{"code":"rate_limited","message":"Please wait a few minutes before trying again.","request_id":"..."}}
```

### 6.4 Publish without approval

```http
409 Conflict
{"error":{"code":"approval_required","message":"This project needs an active, unexpired approval before it can be published.","request_id":"..."}}
```

### 6.5 Public landing shape

```json
{
  "seo": {"meta_title": "...", "meta_description": "...", "default_social_image_media_id": "uuid-or-null", "default_social_image_url": "https://<project>.supabase.co/storage/v1/object/public/site-media/sample/social.png"},
  "sections": [
    {"key": "hero", "position": 1, "payload": {"section_key": "hero", "headline": "...", "introduction": "..."}}
  ],
  "services": [
    {"category": {"id": "...", "slug": "web", "name": "Web"}, "items": [{"id": "...", "slug": "web-development", "title": "Web development", "short_description": "..."}]}
  ],
  "featured_projects": [],
  "proof_figures": [],
  "testimonials": [],
  "client_logos": [],
  "faqs": []
}
```

The SEO block on the landing, site and legal reads returns the absolute `default_social_image_url` whenever the referenced media is live and public and `SUPABASE_URL` is configured; it returns `null` otherwise. The frontend can use it directly as `og:image` without rebuilding a Storage path.

## 7. Open items and limitations

- **D-3:** the `products` entity exists, but no product is published until the decision is confirmed.
- **Email provider:** Resend is assumed; Postmark is the fallback. The outbox contract is provider-neutral.
- **Rate limiting:** D-RATE-LIMIT is closed. Phase 1 runs Cloudflare edge rate-limit rules in front of exactly one API worker. The public enquiry limiter is an in-process fixed window behind a `RateLimiter` protocol and the only FastAPI source of `429`; it is per process, cleared on restart and not shared. `POST /auth/audit` and admin mutations are not rate-limited by FastAPI. No enquiry IP is persisted. Adding a durable store or a second API worker is a later change and needs a contract update.
- **Idempotency:** no general key store in Phase 1. If duplicate enquiries become a real problem, add a small `idempotency_keys` table rather than pretending the API is idempotent.
- **Google Workspace sign-in:** deferred (PRD Should, if approved); Supabase Auth email/password plus TOTP is the Phase 1 path. An SSO provider can be added in Supabase without changing the FastAPI contract.
- **Admin content payloads:** the version `data` shapes are the `CollectionData` discriminated union in `openapi.yaml`, mirrored by `app/features/content/schemas.py`. `tests/test_openapi_contract.py` checks the union, envelopes, discriminators, security, admin annotations, auth/enquiry operations and tags/responses.
- **Frontend client:** the frontend team consumes `openapi.yaml`; client generation is outside this backend contract.
- **Postman:** generate a collection from `openapi.yaml` when runnable examples are needed; do not hand-maintain a second contract.
