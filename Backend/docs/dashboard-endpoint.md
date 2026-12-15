# Admin dashboard endpoint

Standalone reference for `GET /api/v1/admin/dashboard`, the single aggregate overview read for the admin dashboard. The machine-readable contract is [`openapi.yaml`](openapi.yaml); this page records the behaviour implemented in `app/features/dashboard/` and explained in [`api.md`](api.md) §4.11. All example values below are illustrative, not real content, staff or activity.

## Endpoint

| Method | Path                       | Role         | Success                |
| ------ | -------------------------- | ------------ | ---------------------- |
| GET    | `/api/v1/admin/dashboard` | Editor/Admin | `200 DashboardSummary` |

- **Authentication and role.** The caller sends `Authorization: Bearer <supabase-access-token>`. FastAPI verifies the Supabase JWT through JWKS, requires `aal2`, loads the profile from `public.users` by `sub`, rejects missing or disabled profiles, applies the 12-hour idle boundary from `users.last_seen_at`, and admits only the `Admin` and `Editor` roles from `public.users.role`. Valid staff requests refresh `last_seen_at`. JWT claims, `user_metadata`, query parameters and request headers never change the role.
- **Query parameter.** `window_days` is an optional integer from 1 to 365, default `30`. It applies only to `activity`; every other block is independent of it. The validated value is echoed in `window_days`. A non-integer or a value outside 1–365 returns `422 validation_error` with `window_days` in `error.fields`.
- **Success headers.** `Cache-Control: no-store`, `X-Robots-Tag: noindex` and `X-Request-ID`. The response is `application/json`.

## Auth, errors and validation

The OpenAPI operation declares `401`, `403` and `422`. Token verification can also return `503 dependency_unavailable` when the JWKS configuration is missing or the JWKS endpoint is unavailable, and an unexpected unhandled failure uses the last-resort `500 internal_error` handler.

| HTTP | Code                     | When on this route                                                                                                               |
| ---- | ------------------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| 401  | `invalid_token`          | Missing, malformed, wrongly issued or expired Supabase Bearer JWT.                                                               |
| 401  | `session_idle`           | Valid JWT with an enabled `public.users` profile whose `last_seen_at` is absent or at least 12 hours old.                         |
| 403  | `forbidden`              | Valid JWT with no `public.users` profile, a disabled profile, or a profile role that is not `Admin` or `Editor`. An Editor is allowed on this route. |
| 403  | `mfa_required`           | Valid JWT with `aal1` calling this admin route; `aal2` is required.                                                               |
| 422  | `validation_error`       | `window_days` is not an integer or is outside 1–365; `error.fields.window_days` carries the field error.                          |
| 503  | `dependency_unavailable` | JWKS configuration is missing or the JWKS endpoint cannot supply a usable key set during token verification.                     |
| 500  | `internal_error`         | Unexpected unhandled failure; the last-resort handler returns `internal_error` with a generic message and the request id only.    |

Every error uses the envelope in [`api.md`](api.md) §3 and `ErrorResponse` in [`openapi.yaml`](openapi.yaml): `{"error": {"code", "message", "request_id"}}`, with `fields` present only for validation errors and optional `details` for structured non-secret follow-up data. For this route, `fields` contains `window_days` on `422 validation_error`. Error responses also carry `Cache-Control: no-store`, `X-Request-ID`, `X-Robots-Tag: noindex` because the path is under `/api/v1/admin/`, and `WWW-Authenticate: Bearer` on `401`.

Illustrative validation error for `window_days=366`:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Check the highlighted fields.",
    "request_id": "0194f2c0-1a2b-7c3d-8e4f-5a6b7c8d9e0f",
    "fields": {
      "window_days": "Input should be less than or equal to 365"
    }
  }
}
```

For `window_days=0` the field message is `Input should be greater than or equal to 1`. Authentication failures use the same envelope with the status and code from the table above; the route never returns `409`, `404` or a success body for an invalid query.

## Role scoping

| Response block               | Admin                  | Editor                 |
| ---------------------------- | ---------------------- | ---------------------- |
| `generated_at`, `window_days` | included              | included               |
| `content`                    | included               | included               |
| `approvals`                  | included               | included               |
| `media`                      | included               | included               |
| `enquiries`                  | included               | JSON `null`            |
| `staff`                      | included               | JSON `null`            |
| `activity`                   | included               | JSON `null`            |
| `recent_activity`            | included               | JSON `null`            |

The backend decides the shape from `public.users.role`. An Editor still receives the keys `enquiries`, `staff`, `activity` and `recent_activity`, with JSON `null` values; they are not omitted and nothing is filtered out after a full query. For an Editor the service executes no Admin-only query at all: there is no enquiries, invites, users-count or audit-log query. The `null` blocks are therefore a server-side guarantee.

## Response body examples

### Admin (illustrative data)

The following shows every top-level field and every nested field in schema order. All names, titles, addresses, counts and timestamps are illustrative placeholders, not real data.

```json
{
  "generated_at": "2026-12-15T12:00:00Z",
  "window_days": 30,
  "content": {
    "pipeline": {
      "draft": 1,
      "in_review": 1,
      "unpublished_changes": 1,
      "published": 1,
      "total": 4
    },
    "by_section": [
      {
        "id": "sections",
        "label": "Page sections",
        "section": "Page section",
        "href": "/sections",
        "total": 1,
        "to_review": 1
      },
      {
        "id": "services",
        "label": "Services",
        "section": "Service",
        "href": "/services",
        "total": 1,
        "to_review": 1
      },
      {
        "id": "projects",
        "label": "Projects",
        "section": "Project",
        "href": "/projects",
        "total": 1,
        "to_review": 1
      },
      {
        "id": "proof-items",
        "label": "Proof items",
        "section": "Proof item",
        "href": "/proof-items",
        "total": 0,
        "to_review": 0
      },
      {
        "id": "faqs",
        "label": "FAQs",
        "section": "FAQ",
        "href": "/faqs",
        "total": 1,
        "to_review": 0
      },
      {
        "id": "legal-pages",
        "label": "Legal pages",
        "section": "Legal page",
        "href": "/legal-pages",
        "total": 0,
        "to_review": 0
      }
    ],
    "review_queue": {
      "total": 3,
      "items": [
        {
          "id": "00000000-0000-7000-8000-000000000011",
          "title": "Hero",
          "collection": "page-sections",
          "href": "/sections",
          "status": "draft",
          "section": "Page section",
          "owner": "Example Owner",
          "updated_at": "2026-12-15T11:00:00Z"
        },
        {
          "id": "00000000-0000-7000-8000-000000000012",
          "title": "Example service category",
          "collection": "service-categories",
          "href": "/services",
          "status": "in_review",
          "section": "Service",
          "owner": null,
          "updated_at": "2026-12-15T10:30:00Z"
        },
        {
          "id": "00000000-0000-7000-8000-000000000013",
          "title": "Example project",
          "collection": "projects",
          "href": "/projects",
          "status": "draft",
          "section": "Project",
          "owner": "Example Owner",
          "updated_at": "2026-12-15T09:15:00Z"
        }
      ]
    }
  },
  "approvals": {
    "active": 2,
    "next_expiry": "2026-12-20",
    "expiring": [
      {
        "id": "00000000-0000-7000-8000-000000000021",
        "record_title": "Example project",
        "record_kind": "Project approval",
        "href": "/projects/00000000-0000-7000-8000-000000000031",
        "expires_on": "2026-12-20",
        "days_left": 5
      }
    ]
  },
  "media": {
    "total": 8,
    "private": 3
  },
  "enquiries": {
    "total": 10,
    "new": 4,
    "in_progress": 2,
    "closed": 4,
    "oldest_unanswered_days": 9
  },
  "staff": {
    "active": 4,
    "mfa_enrolled": 3,
    "pending_invites": [
      {
        "id": "00000000-0000-7000-8000-000000000041",
        "name": "Example Invitee",
        "email": "invitee@example.test",
        "role": "Editor",
        "expires_at": "2026-12-20T12:00:00Z"
      }
    ]
  },
  "activity": {
    "publishes": 12,
    "edits": 31,
    "contributors": 3,
    "last_change_at": "2026-12-15T11:30:00Z"
  },
  "recent_activity": [
    {
      "id": "00000000-0000-7000-8000-000000000051",
      "summary": "Published Page section",
      "actor": "Example Admin",
      "created_at": "2026-12-15T11:30:00Z"
    },
    {
      "id": "00000000-0000-7000-8000-000000000052",
      "summary": "Recorded approval",
      "actor": null,
      "created_at": "2026-12-15T10:45:00Z"
    }
  ]
}
```

In this illustrative example `approvals.active` is 2 while `approvals.expiring` has one item: the other active approval has no expiry date (or expires beyond the 14-day window), so it counts in `active` and can affect `next_expiry` without appearing in `expiring`.

### Editor (illustrative zero-state data)

An Editor receives the same top-level keys and the same `content`, `approvals` and `media` shapes and calculations. Only the four Admin-only blocks are `null`. This complete zero-state example is schema-valid and illustrative, not real data:

```json
{
  "generated_at": "2026-12-15T12:00:00Z",
  "window_days": 30,
  "content": {
    "pipeline": {
      "draft": 0,
      "in_review": 0,
      "unpublished_changes": 0,
      "published": 0,
      "total": 0
    },
    "by_section": [
      {"id": "sections", "label": "Page sections", "section": "Page section", "href": "/sections", "total": 0, "to_review": 0},
      {"id": "services", "label": "Services", "section": "Service", "href": "/services", "total": 0, "to_review": 0},
      {"id": "projects", "label": "Projects", "section": "Project", "href": "/projects", "total": 0, "to_review": 0},
      {"id": "proof-items", "label": "Proof items", "section": "Proof item", "href": "/proof-items", "total": 0, "to_review": 0},
      {"id": "faqs", "label": "FAQs", "section": "FAQ", "href": "/faqs", "total": 0, "to_review": 0},
      {"id": "legal-pages", "label": "Legal pages", "section": "Legal page", "href": "/legal-pages", "total": 0, "to_review": 0}
    ],
    "review_queue": {
      "total": 0,
      "items": []
    }
  },
  "approvals": {
    "active": 0,
    "next_expiry": null,
    "expiring": []
  },
  "media": {
    "total": 0,
    "private": 0
  },
  "enquiries": null,
  "staff": null,
  "activity": null,
  "recent_activity": null
}
```

### Top-level fields

| Field             | Type                              | Meaning                                                                                                  |
| ----------------- | --------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `generated_at`    | string, date-time                 | UTC instant the summary was generated, in ISO-8601 `Z` form. It is also the UTC instant used by the Admin-only time calculations (`enquiries`, `staff`, `activity` and `recent_activity`). |
| `window_days`     | integer, 1–365                    | Echoes the validated query value (default `30`). Applies only to `activity`.                             |
| `content`         | `DashboardContent`                | Pipeline, six section rows and review queue.                                                             |
| `approvals`       | `DashboardApprovals`              | Active approval count, earliest expiry and approvals expiring within 14 days.                            |
| `media`           | `DashboardMedia`                  | Total and private non-deleted media counts.                                                              |
| `enquiries`       | `DashboardEnquiries` or `null`    | Admin only; JSON `null` for Editors.                                                                     |
| `staff`           | `DashboardStaff` or `null`        | Admin only; JSON `null` for Editors.                                                                     |
| `activity`        | `DashboardActivity` or `null`     | Admin only; JSON `null` for Editors.                                                                     |
| `recent_activity` | array of `DashboardRecentActivity` or `null` | Admin only; JSON `null` for Editors.                                                            |

All Dashboard models use `snake_case` fields and Pydantic `extra="forbid"`; timestamps are RFC 3339 UTC (`Z`) and dates are `YYYY-MM-DD`.

## Field semantics

### Content

Content counts cover the seven reviewed collections: `page-sections`, `services`, `service-categories`, `projects`, `proof-items`, `faqs` and `legal-pages`. `products` and `site-settings` are excluded from all content, section and queue counts. Every count excludes rows with `deleted_at IS NOT NULL`.

`pipeline` has four exclusive buckets and their total:

| Field                 | Rule                                                                                                             |
| --------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `draft`               | `published_version_id IS NULL AND draft_state = 'draft'`.                                                        |
| `in_review`           | `published_version_id IS NULL AND draft_state = 'in_review'`.                                                    |
| `unpublished_changes` | `published_version_id IS NOT NULL AND draft_version_id IS DISTINCT FROM published_version_id`.                   |
| `published`           | `published_version_id IS NOT NULL AND draft_version_id IS NOT DISTINCT FROM published_version_id`.               |
| `total`               | Sum of the four buckets; equals non-deleted identity rows in the seven reviewed collections.                      |

Non-published is `draft + in_review + unpublished_changes`; the `published` bucket is not part of non-published.

`by_section` always has six rows in this exact order, zero-filled when a group has no records. Each row is `{id, label, section, href, total, to_review}`. `total` is the non-deleted record count in the group's collections; `to_review` is the non-published count in those collections. The `services` row sums `services` and `service-categories`.

| Order | `id`           | `label`        | `section`     | `href`           | Collections included                 |
| ----- | -------------- | -------------- | ------------- | ---------------- | ------------------------------------ |
| 1     | `sections`     | `Page sections` | `Page section` | `/sections`      | `page-sections`                      |
| 2     | `services`     | `Services`     | `Service`     | `/services`      | `services`, `service-categories`     |
| 3     | `projects`     | `Projects`     | `Project`     | `/projects`      | `projects`                           |
| 4     | `proof-items`  | `Proof items`  | `Proof item`  | `/proof-items`   | `proof-items`                        |
| 5     | `faqs`         | `FAQs`         | `FAQ`         | `/faqs`          | `faqs`                               |
| 6     | `legal-pages`  | `Legal pages`  | `Legal page`  | `/legal-pages`   | `legal-pages`                        |

`review_queue` is `{total, items}`:

- `total` is the full non-published count across the seven reviewed collections. It equals `pipeline.draft + pipeline.in_review + pipeline.unpublished_changes` and the sum of `by_section[].to_review`; it is never capped.
- `items` holds at most the newest 50 non-published records, ordered by identity `updated_at DESC, id DESC`. Live records with unpublished changes are included; published-clean records (`draft_version_id IS NOT DISTINCT FROM published_version_id`) and soft-deleted records are excluded. Each reviewed collection is queried with a joined `LIMIT 50` and the candidates are merged to the newest 50 across all collections.
- Each item is `{id, title, collection, href, status, section, owner, updated_at}`:
  - `id`: content identity UUID.
  - `title`: resolved from the draft version, falling back to the published version, then to an identity fallback where one exists:
    - `page-sections`: fixed map on `section_key` (`hero` → `Hero`, `proof_figures` → `Proof figures`, `services` → `Services`, `not_sure` → `Not sure`, `featured_work` → `Featured work`, `how_we_work` → `How we work`, `about` → `About`, `testimonials` → `Testimonials`, `faqs` → `FAQs`, `contact` → `Contact`); no version needed.
    - `services`: `service_versions.title`, fallback `services.slug`.
    - `service-categories`: `service_category_versions.name`, fallback `service_categories.slug`.
    - `projects`: `project_versions.title`, fallback `projects.slug`.
    - `proof-items`: humanised `proof_items.kind` (`Figure`, `Testimonial`, `Logo`); no version needed.
    - `faqs`: `faq_versions.question`; there is no non-version identifier, so a versionless FAQ returns an empty string `""` (the application always creates a draft FAQ version at creation).
    - `legal-pages`: `legal_page_versions.title`, fallback `legal_pages.page_key`; seeded legal-page identities with both pointers null still appear as non-published records titled by `page_key`.
  - `collection`: one of the seven reviewed collection keys.
  - `href`: collection listing path: `page-sections` → `/sections`, `services` → `/services`, `service-categories` → `/services`, `projects` → `/projects`, `proof-items` → `/proof-items`, `faqs` → `/faqs`, `legal-pages` → `/legal-pages`.
  - `status`: identity `draft_state`: `draft` or `in_review`.
  - `section`: singular screen label: `Page section`, `Service` (`services` and `service-categories`), `Project`, `Proof item`, `FAQ`, `Legal page`.
  - `owner`: `users.name` resolved from identity `updated_by_user_id`, or `null` when absent. Never an email address.
  - `updated_at`: identity `updated_at` in ISO-8601 UTC.

### Approvals

Approvals use the Europe/London civil date (`london_today`, the same rule as the approvals API).

- `active` counts approvals where `revoked_at IS NULL`, `approved_on <= today`, and `expires_on IS NULL OR expires_on >= today`. Revoked, future-dated and expired approvals are excluded.
- `next_expiry` is the minimum non-null `expires_on` across active approvals, or `null` when active approvals have no expiry date or there are no active approvals.
- `expiring` is active approvals whose `expires_on` is from today through today + 14 days inclusive (0–14 days left). It is uncapped and has no cursor, and is ordered by `days_left ASC, id ASC`.
- Each `expiring` item is `{id, record_title, record_kind, href, expires_on, days_left}`:

| Field          | Meaning                                                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`           | Approval UUID.                                                                                                                                                |
| `record_title` | `project_versions.title` for an approved project version, or the humanised proof kind (`Figure`, `Testimonial`, `Logo`) for a proof-item version.             |
| `record_kind`  | `Project approval` or `Proof approval` only. There is no `Client approval` kind.                                                                              |
| `href`         | `/projects/{project_id}` resolved through `project_versions.project_id`, or `/proof-items/{proof_item_id}` resolved through `proof_item_versions.proof_item_id`. |
| `expires_on`   | Civil date `YYYY-MM-DD` in Europe/London terms.                                                                                                               |
| `days_left`    | `(expires_on - london_today()).days`, from 0 to 14 for `expiring` items.                                                                                      |

### Media

`media` is `{total, private}` over non-deleted media rows (`deleted_at IS NULL`). `total` counts those rows and `private` counts those with `visibility = 'private'`; public media contributes to `total` only. Soft-deleted media is excluded. The response never includes storage keys, object paths, media URLs or original filenames.

### Enquiries (Admin only)

`enquiries` is `{total, new, in_progress, closed, oldest_unanswered_days}`; it is JSON `null` for Editors.

- `new`, `in_progress` and `closed` count enquiry statuses `New`, `In progress` and `Closed` (the status CHECK values). `total` is their sum.
- `oldest_unanswered_days` is the whole-day difference `floor(now - min(created_at))` over `status = 'New'`, using the UTC `generated_at` instant, or `null` when there is no `New` enquiry.
- The block never returns a name, email address, company, service label, message or note body.

### Staff (Admin only)

`staff` is `{active, mfa_enrolled, pending_invites}`; it is JSON `null` for Editors.

- `active` counts `public.users` rows with `disabled_at IS NULL`. `mfa_enrolled` counts active rows with `mfa_enrolled_at IS NOT NULL`.
- `pending_invites` contains every invite with `accepted_at IS NULL`, `revoked_at IS NULL` and `expires_at > now`, ordered `created_at DESC, id DESC`. It is uncapped and has no cursor. Accepted, revoked and expired invites are excluded.
- Each invite item is `{id, name, email, role, expires_at}` with role `Admin` or `Editor`; `expires_at` is an ISO-8601 UTC timestamp.
- `email` is the only email address in the response. It appears only in this Admin-only block, matching the existing Admin invites endpoint; it is never logged or audited, and the invite token hash is never returned.

### Activity (Admin only)

`activity` is `{publishes, edits, contributors, last_change_at}`; it is JSON `null` for Editors. It reads `audit_log` rows with `created_at >= now - window_days days` and `created_at <= now`, using the UTC `generated_at` instant as `now`. Both bounds are inclusive. `window_days` affects this block only.

| Field           | Rule                                                                                                                                                                       |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `publishes`     | Count of `content.publish` and `content.rollback` actions in the window.                                                                                                   |
| `edits`         | Count of `content.create` and `content.draft` actions in the window.                                                                                                       |
| `contributors`  | Count of distinct non-null `actor_user_id` values over any `content.*` action in the window.                                                                               |
| `last_change_at`| Maximum `created_at` over any `content.*` action in the window, or `null` when none.                                                                                       |

`content.submit`, `content.order`, `content.unpublish` and `content.delete` do not increment `publishes` or `edits`, but they count toward `contributors` and can set `last_change_at`. Actions outside `content.*`, such as `approval.record`, do not contribute to this block.

### Recent activity (Admin only)

`recent_activity` is an array of at most 5 `audit_log` rows with `created_at >= audit_cutoff(now)`, where `audit_cutoff(now)` is `now` minus 12 calendar months (the existing audit retention window, with calendar-month day clamping). It is JSON `null` for Editors. Rows are ordered `created_at DESC, id DESC` and any action is eligible. `window_days` does not affect this block.

Each item is `{id, summary, actor, created_at}`: `summary` is `audit_log.summary`, `actor` is `users.name` resolved from `actor_user_id` or `null` when absent, and `created_at` is ISO-8601 UTC. The block never returns `changes`, `ip_address`, `user_agent`, message bodies or tokens. The exact cutoff instant is included (`>=`); older rows are excluded.

## Privacy and query behaviour

- Enquiry contents and contacts are never returned; `enquiries` gives only aggregate counts and the age of the oldest `New` enquiry.
- Media storage keys, object paths, media URLs and original filenames are never returned.
- Audit `changes`, IP addresses, user agents, tokens and secrets are never returned; `recent_activity` returns only `summary`, `actor` and timestamps.
- Invite emails and audit summaries/actors appear only in Admin-only blocks. Editors receive `null` for those blocks, and the backend executes no Admin-only query for them.
- Responses are `Cache-Control: no-store` and `X-Robots-Tag: noindex`. Query results are never logged, and request completion logs omit the query string. Responses never include secrets or error internals.
- The service uses a fixed set of aggregate queries independent of row count: one `UNION ALL` aggregate over the seven reviewed collections for content counts, one joined `LIMIT 50` query per reviewed collection for the review queue merged to 50, and one query each for approvals, media, enquiries, staff counts, pending invites, activity and recent activity. Admin-only queries are skipped for Editors. No latency or throughput target is claimed here; this page states query shape only.

## Related documents

- [`openapi.yaml`](openapi.yaml): path `/api/v1/admin/dashboard` and the `DashboardSummary` schemas.
- [`api.md`](api.md) §4.11: the narrative contract for the admin dashboard.
- [`backend.md`](backend.md): endpoint catalogue, authentication outcomes, error envelope and privacy rules.
- [`README.md`](README.md): documentation map and source-of-truth rules.
