# Backend follow-ups: current-state assessment and implemented record

Status: implemented record, 20 December 2026. Feedback: “Backend known issues and
follow-ups”, compiled 10 December 2026. Assessed against HEAD `0611737` on
`prabesh-00` and the current repository paths on 20 December 2026. The feedback
file itself is not stored in this repository; this page records the verified
disposition, the implementation plan and the completed follow-up commits. The
workstreams were implemented on `prabesh-00` through `3bda722`, followed by the
docs-only consistency pass; the assessment below is retained as the audit trail.

## A. Current-state assessment

| Item | Verified state at `0611737` | Status |
| --- | --- | --- |
| B1 — Editor draft deletion | `DELETE /api/v1/admin/content/{collection}/{id}` still uses `require_admin`; `workflow.delete_content` has no Editor ownership/state path; contract, docs and harness still treat content deletion as Admin-only. | **Done** — `7e247c4` |
| B2 — Staff display name | `UserPatch`, `users.service.update_user` and the router accept only `role` and `disabled`; `validate_display_name` exists; no audit action or harness form for a name change. | **Done** — `6e59ea7` |
| B4 — Editor media deletion | `DELETE /api/v1/admin/media/{id}` still uses `require_admin`; `media.lifecycle.delete_media` checks existence and references only; contract, docs and harness still treat media deletion as Admin-only. | **Done** — `78915e1` |
| P1 — Media ordering index | Only `ix_media_uploader_user_id` and `uq_media_bucket_key` exist on `media`; live list orders `(created_at DESC, id DESC)`. | **Done** — `014b18f` (revision `f849fbbed994`) |
| P3 — Enquiries default list index | Only `ix_enquiries_status_created_at (status, created_at DESC)` serves status ordering; unfiltered list orders `(created_at DESC, id DESC)`. | **Done** — `014b18f` (revision `f849fbbed994`) |
| P4 — Content admin ordering index | Six ordered collections have `ix_<table>_published_order (published_sort_order)` partial on `published_version_id IS NOT NULL AND deleted_at IS NULL`; admin lists include drafts and order by `(published_sort_order, id)`. | **Done** — `014b18f` (revision `f849fbbed994`) |
| P5 — Content list keyset paging | `content/queries.list_content` still uses offset cursors and `OFFSET`; other admin lists use keyset cursors. | **Done** — `3bda722` |
| Dropped index candidates | Search trigram, `approvals.expires_on`, audit `action` and content version-list `created_at` indexes are absent. | **Remain dropped** |
| Feedback section 3 — Dashboard | Current implementation follows the data-only contract in `docs/dashboard-endpoint.md`, `docs/api.md` §4.11 and `docs/openapi.yaml`; no production admin app exists in this repository. | **Superseded / no code work required** |

### B1 — Editor draft deletion

Assessment at `0611737`:

- `Backend/app/features/content/router.py` declares
  `DELETE /api/v1/admin/content/{collection}/{id}` with `require_admin`
  (`delete_admin_content`). Editors receive `403 forbidden` before the service
  runs.
- `Backend/app/features/content/workflow.py` `delete_content` locks the live
  identity, refuses fixed collections with `409 invalid_state`, runs
  `invariants.validate_delete` (category references return `409
  category_in_use`), refuses a published pointer with `409 invalid_state`, then
  soft-deletes and writes `content.delete`. It has no Editor ownership or review
  state path.
- At assessment, `docs/openapi.yaml` marked the operation
  `x-required-role: Admin`. `docs/api.md` §2.2 and §4.5, `docs/backend.md` role
  matrix and endpoint catalogue, `docs/design.md` §5.4 and the module notes, and
  the `docs/security-review.md` / `docs/deployment.md` role statements said
  Editors could not delete content.
- The harness hides Delete from Editors: `DeletePanel` in
  `Frontend/src/components/admin/content-editor-view.tsx` treats delete as an
  Admin capability (`canRole(role, "publish")` / `canRole(role, "delete")` in
  `Frontend/src/lib/admin/collections.ts` only returns `true` for Admin). The
  content page already passes `profileId` and the item detail to the view, and
  `deleteContentAction` is role-agnostic.
- Ownership data gap: `ContentItemSummary` /
  `ContentItemDetail` expose `updated_by` but not the identity’s
  `created_by_user_id`. Versions expose `created_by`, but that is the author of
  a particular version and can differ from the identity creator after an Admin
  or another Editor saves a draft. Media already exposes `uploader`
  (`UserSummary | null`) in `MediaOut`; content does not have the equivalent
  identity creator. Showing the delete control accurately for a strict
  ownership rule therefore needs an additive `created_by` field on content
  summaries/detail (resolved from `identity.created_by_user_id`, null-safe).
- Error conventions in `Backend/app/core/errors.py` and `docs/api.md` §3:
  `403 forbidden` is the existing role/access refusal and can cover an Editor
  who is not the owner; `409 invalid_state` is the existing state-conflict code
  for fixed collections, published pointers and other disallowed states;
  `409 category_in_use` remains the category-reference refusal; malformed input
  remains `422 validation_error`; missing/soft-deleted items remain `404
  not_found`.
- `docs/backend.md` and `docs/schema.md` confirm the database has no separate
  content-delete guard beyond pointers, triggers and category references; the
  ownership and role rule belongs in the service.

**Resolved decision — B1 ownership rule.** The owner confirmed the stricter
rule during implementation: **an Editor may delete only an item they created**
(`identity.created_by_user_id == actor.id`), and only while it is not fixed,
not published (`published_version_id IS NULL`) and in `draft_state == "draft"`.
An item in review returns `409 invalid_state`; an Editor can return it to
`draft` by saving a draft change. An item with a null `created_by_user_id` (for
example a legacy row) is Admin-only (`403 forbidden`). The alternative “any
draft” branch was not taken. The implemented contract exposes identity
`created_by` on `ContentItemSummary` / `ContentItemDetail`, resolved from
`created_by_user_id` rather than `draft.created_by`, and the policy, contract,
docs and harness were committed as `7e247c4`.

### B2 — Staff display name editing

Assessment at `0611737`:

- `Backend/app/features/users/schemas.py` `UserPatch` accepts only `role` and
  `disabled` (`extra="forbid"`, `require_a_change`). `users.service.update_user`
  and `users.router.update_staff_user` pass only those two fields.
- `Backend/app/core/validation.py` `validate_display_name` trims the value,
  rejects an empty/whitespace-only value and rejects C0 control characters and
  DEL, while keeping normal Unicode letters, marks, punctuation and emoji.
  `InviteCreate` already applies it with `min_length=1, max_length=200`.
- `docs/openapi.yaml` `UserPatch` has only `role` and `disabled`;
  `docs/api.md` §4.10 says PATCH accepts `role, disabled`; the existing contract
  test rejects a `{"name": "x"}` body. The harness `UsersView` offers role,
  disable, password reset and MFA reset only, and
  `Frontend/src/app/admin/(protected)/users/actions.ts` has no name action.
- Existing user audit actions are `user.role_change` (`{"from": ..., "to":
  ...}`), `user.disable` (`{"disabled": true}`) and `user.enable`
  (`{"disabled": false}`). `record_audit` filters sensitive keys and email
  addresses, but staff display names are still personal data and the shared
  standard says metadata only. The safest audit treatment is a new
  `user.name_change` action with a generic summary such as “Staff display name
  changed.” and no old/new names in `summary` or `changes` (empty `changes`).

Implemented in `6e59ea7`: `PATCH /admin/users/{id}` accepts optional `name`
alongside `role` and `disabled`, uses the shared display-name validation, writes
metadata-only `user.name_change`, preserves the last-Admin guard for role and
disabled changes, and the harness Users screen includes the name edit.

### B4 — Editor media deletion

Assessment at `0611737`:

- `Backend/app/features/media/router.py` declares `DELETE
  /api/v1/admin/media/{id}` with `require_admin` (`delete_media`).
- `Backend/app/features/media/lifecycle.py` `delete_media` locks a live
  (`deleted_at IS NULL`) media row `FOR UPDATE`, returns `404 not_found` when
  missing/already deleted, calls `media_is_referenced` (single map in
  `media/references.py`, derived from collection declarations plus approval
  evidence) and returns `409 media_in_use`, then soft-deletes and audits
  `media.delete` with visibility only. It does not inspect role or uploader.
- `MediaOut` (`Backend/app/features/media/schemas.py`) already exposes
  `uploader: UserSummary | null`, backed by `media.uploader_user_id` (nullable
  FK to `users.id`). The media detail page passes role only; `MediaDetailView`
  hides Delete for Editors with `canRole(role, "delete")`, and
  `MediaLibraryView` says deletion is Admin-only.
- At assessment, `docs/openapi.yaml`, `docs/api.md` §2.2/§4.8,
  `docs/backend.md`, `docs/design.md` and the security/deployment role
  statements said media deletion was Admin-only.

**Required B4 rule (implemented in `78915e1`).** Admin behaviour is unchanged:
an Admin may soft-delete any live, unreferenced media row (including rows with a
null or different uploader). An Editor may soft-delete only live media where
`uploader_user_id == actor.id` and nothing references it. A null uploader, or
another user’s upload, is Admin-only (`403 forbidden`). A referenced row remains
`409 media_in_use` and stays live, including the existing approval-evidence
trigger and `FOR UPDATE` / `FOR SHARE` serialisation. “Live” means
`deleted_at IS NULL`; both public and private media they uploaded are covered.
No schema change was needed because `uploader` was already in the contract. The
router now uses `require_staff`, `lifecycle.delete_media` enforces uploader
ownership before the reference map, and the detail/library views guide
own-upload deletion with backend-authoritative wording.

### Performance indexes

The follow-up index migration is implemented in `014b18f` as revision
`f849fbbed994` with `down_revision = "b4e7c2a9d1f5"`. It creates the eight
indexes below and keeps every existing index and guard. The repository now has
six Alembic revisions with head `f849fbbed994`; at assessment (`0611737`) there
were five revisions with head `b4e7c2a9d1f5`, and the initial migration
contained 55 `create_index` calls plus 5 in the Supabase Auth migration.
`uv run alembic check` is the drift check and reports no new operations.

- **P1 — media ordering.** At assessment, aside from its primary key, `media`
  had only `ix_media_uploader_user_id` and `uq_media_bucket_key`.
  `media/queries.list_media` filters `deleted_at IS NULL` and orders
  `(created_at DESC, id DESC)`. Implemented in `f849fbbed994`:
  `ix_media_live_created_at` on `(created_at DESC, id DESC) WHERE deleted_at IS
  NULL`, declared on `Media` in `Backend/app/db/models/operations.py` with
  `Index("ix_media_live_created_at", desc("created_at"), desc("id"),
  postgresql_where=text("deleted_at IS NULL"))`.
- **P3 — enquiries default list.** `enquiries` already had
  `ix_enquiries_status_created_at (status, created_at DESC)`, plus email,
  service and consent-version indexes, and no `created_at`-only index.
  `enquiries/queries.list_enquiries` orders `(created_at DESC, id DESC)` when
  unfiltered. Implemented in `f849fbbed994`: `ix_enquiries_created_at` on
  `(created_at DESC, id DESC)` (non-partial; enquiries have no `deleted_at`),
  declared on `Enquiry` in `operations.py` with
  `Index("ix_enquiries_created_at", desc("created_at"), desc("id"))`.
- **P4 — content admin ordering.** The ordered collections are exactly six:
  `faqs`, `products`, `projects`, `proof_items`, `service_categories` and
  `services`. `ordered_identity_args` in `Backend/app/db/models/common.py`
  keeps the public partial index `ix_<table>_published_order
  (published_sort_order) WHERE published_version_id IS NOT NULL AND
  deleted_at IS NULL`. Implemented in `f849fbbed994`: `ix_<table>_live_order` on
  `(published_sort_order, id) WHERE deleted_at IS NULL` for each of the six,
  while keeping the existing public partial indexes.
- **P5 — content list paging.** At assessment, `content/queries.list_content`
  used `decode_offset_cursor` / `encode_offset_cursor` and `.offset(offset)`
  from `Backend/app/core/pagination.py`; those offset helpers were used only
  there. Media, enquiries, audit, users, invites, content versions and approvals
  already used keyset `(created_at DESC, id DESC)` cursors. The declared admin
  orders were not all `(id,)`: ordered collections use
  `(published_sort_order, id)`, `page-sections` uses `(position, id)`,
  `legal-pages` uses the fixed rank `privacy=0, cookies=1, terms=2,
  accessibility=3, else 4` then `id`, and `site-settings` uses
  `(settings_key, id)`. Implemented in `3bda722`: each collection adapter
  declares a `ListOrder` descriptor with SQLAlchemy order expressions, cursor
  value types, id tie-breaker and row key reader; `content/queries.py` builds
  ORDER BY and the keyset predicate from that declaration;
  `content/workflow.py::order_content` uses the same order; and
  `app/core/pagination.py` owns the generic opaque keyset cursor codec. Invalid,
  tampered or wrong-order cursors return `422 validation_error` with
  `fields.cursor`; the offset helpers are removed.

The dropped candidates stay dropped: no search trigram extension/index exists
(only `citext` is used), and there is no index on `approvals.expires_on`, audit
`action`, or content-version-list `created_at`. Nothing in the current code or
tests changes that evidence.

### Feedback section 3 — dashboard reconciliation (superseded)

The dashboard section of the 10 December feedback refers to an older dashboard
proposal and older paths. It is **superseded by
[`../dashboard-endpoint.md`](../dashboard-endpoint.md)**, which matches the
current backend, OpenAPI and tests. No backend dashboard code work was required
for feedback section 3 unless the owner wants the external feedback file
rewritten; `dashboard-endpoint.md` was unchanged by the final docs consistency
pass.

| Feedback/dashboard concern | Verified current implementation |
| --- | --- |
| Path and clients | `GET /api/v1/admin/dashboard` (`Backend/app/features/dashboard/router.py`). Typed client `Frontend/src/lib/api/services/dashboard.ts` (`getDashboard`). Presentation mapping `Frontend/src/lib/admin/dashboard.ts` uses the generated `collection-model.generated.ts` descriptor for groups, labels and links. |
| Production admin app | `Admin/README.MD` is an empty placeholder; `Frontend/` is the local verification harness, not the production frontend. |
| Content shape | `content` uses `by_collection`, not `by_section`: exactly seven zero-filled rows in fixed order for `page-sections`, `services`, `service-categories`, `projects`, `proof-items`, `faqs` and `legal-pages`, each `{collection, total, to_review}`. `products` and `site-settings` are excluded. |
| Review queue | Items are `{id, title, collection, status, owner, updated_at}` (no `href` or `section`). Page sections and proof items return raw keys (`section_key`, `kind`); the UI humanises them with the generated labels. Fallback rules for versionless identities are in `dashboard-endpoint.md` §Content: slug for services/categories/projects, `page_key` for legal pages, empty string for a versionless FAQ. Newest 50 ordered `updated_at DESC, id DESC`; `total` is uncapped non-published count. |
| Approvals | `approvals` includes `expiring_window_days: 14`. `expiring` items are `{id, record_id, record_title, record_kind, expires_on, days_left}` (no `href`), uncapped, ordered `days_left ASC, id ASC`, active and expiring from Europe/London today through today + 14 days. `record_kind` is only `Project approval` or `Proof approval`; there is no `Client approval` kind. |
| Activity | `publishes` counts `content.publish` and `content.rollback`; `edits` counts `content.create` and `content.draft`; `contributors` counts distinct non-null `actor_user_id` over `content.*` actions; `last_change_at` is the maximum `created_at` over `content.*` actions in the `window_days` window (or `null`). |
| Recent activity | `recent_activity` is the latest 5 `audit_log` rows at or after `audit_cutoff(now)` (12 calendar months), ordered `created_at DESC, id DESC`, with `{id, summary, actor, created_at}` only. |
| Role scoping | Admins receive all blocks. Editors receive `content`, `approvals` and `media`; `enquiries`, `staff`, `activity` and `recent_activity` are present as JSON `null`, and the service runs no Admin-only query for an Editor. Role comes only from `public.users`; query parameters, headers and JWT metadata do not change it. |
| Headers and query shape | Responses carry `Cache-Control: no-store`, `X-Robots-Tag: noindex` and `X-Request-ID`. The service uses a fixed set of feature-owned summary queries (one union aggregate for content counts, joined limit-50 queries per reviewed collection merged to 50, and one query per other summary), not per-record reads. No p95 or latency target is claimed. |
| Evidence | `tests/test_admin_dashboard_contract.py`, `tests/test_admin_dashboard_content.py`, `tests/test_admin_dashboard_admin_blocks.py`, `tests/test_feature_summaries.py`, `Backend/docs/api.md` §4.11, `Backend/docs/dashboard-endpoint.md` and `Frontend/src/lib/admin/dashboard.test.ts`. |

`Backend/docs/dashboard-endpoint.md` is current and is not changed by this
assessment. Older feedback fragment paths and example OpenAPI files are
outdated; the canonical files are `Backend/docs/openapi.yaml`,
`Backend/docs/api.md` and `Backend/docs/dashboard-endpoint.md`.

### Old-path-to-current-path mapping

| Old location referenced by the feedback or earlier docs | Current location |
| --- | --- |
| `Backend/app/services/admin_users.py`; `Backend/app/api/routes/admin_users.py` | `Backend/app/features/users/{service,router}.py` |
| `Backend/app/services/approvals.py` | `Backend/app/features/approvals/{service,policy,summary}.py` |
| `Backend/app/services/audit.py`; `Backend/app/schemas/audit.py` | `Backend/app/features/audit/{service,summary,schemas}.py` |
| `Backend/app/services/dashboard.py`; `Backend/app/api/routes/admin_dashboard.py`; `Backend/app/schemas/dashboard.py` | `Backend/app/features/dashboard/{service,router,schemas}.py` plus per-feature `summary.py` modules and `Backend/docs/dashboard-endpoint.md` |
| `Backend/app/services/revalidation.py`; old `content/{lifecycle,common,drafting,publishing}.py` | `Backend/app/features/content/revalidation.py`, `workflow.py`, `records.py`, `queries.py`, `invariants.py`, `publication.py` |
| Old `media/{manage,upload,reconcile,storage_ops}.py`; former `app/features/media/policy.py` (was still named in ADR 0011 and `backend.md` §9) | `Backend/app/features/media/{lifecycle,queries,references,responses,storage}.py` and shared `Backend/app/db/media_rules.py`. There is no `media/policy.py`; the final docs consistency pass corrected those references to `app/db/media_rules.py`, `media/lifecycle.py` and `media/references.py`. |
| Old `public_site/{loaders,sql}.py`; `app/services/public_content.py` | `Backend/app/features/public_site/published.py` with thin `landing.py`, `site.py`, `legal.py`, `helpers.py` projections |
| `Backend/app/api/routes/*.py`; `Backend/app/api/deps.py` | `Backend/app/features/<feature>/router.py` (enquiries split into `router_admin.py` and `router_public.py`); auth dependencies in `Backend/app/features/auth/dependencies.py`; app entry remains `Backend/app/main.py` |
| `Backend/app/models/*.py` | `Backend/app/db/models/{common,auth,editorial,operations,supabase_auth}.py` |
| `Backend/app/schemas/*.py` | Per-feature `schemas.py`; payload models in `Backend/app/features/content/payloads.py`; shared response contracts in `Backend/app/core/contracts.py`; `app/schemas/validation.py` moved to `Backend/app/core/validation.py` |
| `admin/...` dashboard proposal and old OpenAPI fragments | No production admin app in this repo; `Admin/README.MD` is an empty placeholder. Harness UI lives in `Frontend/src/app/admin/(protected)/...`, `Frontend/src/components/admin/...`, `Frontend/src/lib/admin/...`, typed services in `Frontend/src/lib/api/services/...`, generated types in `Frontend/src/lib/api/schema.d.ts`. Canonical contract is `Backend/docs/openapi.yaml` and `Backend/docs/dashboard-endpoint.md`. |

Adjacent documentation drift noticed during verification (outside the feedback
scope): ADR 0011 and `docs/backend.md` §9 named `app/features/media/policy.py`
while the current shared Media rules are in `app/db/media_rules.py`; the
`docs/plan.md` dashboard ticket `P6.3b` was shown as unchecked even though the
implementation and tests existed. The final docs consistency pass corrected both
to the current modules (`app/db/media_rules.py`, `media/lifecycle.py`,
`media/references.py`) and ticked `P6.3b` with its dashboard proof commits.
`dashboard-endpoint.md` was not changed.

### Implementation record

All workstreams in section B are implemented and committed on `prabesh-00` as
recorded above: B2 `6e59ea7`, B1 `7e247c4`, B4 `78915e1`, P1/P3/P4 `014b18f`
(revision `f849fbbed994`) and P5 `3bda722`. B1, B2 and B4 made no schema change;
the only new migration is the follow-up index revision. Dropped index candidates
remain dropped; feedback section 3 (dashboard) required no code work and
`docs/dashboard-endpoint.md` is unchanged. The final docs consistency pass
refreshed suite counts, status, migration head references and old-path drift.
A review-fix commit `39d8a9e` (`Address review findings on backend follow-ups`)
added two regression tests. Verification after the follow-up workstreams and
review fixes: 532 Backend tests, 398 Frontend tests across 69 files, schema head
`f849fbbed994`.

## B. Implementation plan

All workstreams were implemented on `prabesh-00`; nothing was pushed, amended,
rebased or force-pushed. Each workstream committed its backend code, OpenAPI
contract, docs and generated frontend types in the same change so the repository
stayed in step. The work followed ADR 0011/0012: feature modules own rules,
routers stay thin, collection declarations own collection facts, and database
guards remain the last line.

### B1 — Editor deletion of own drafts

**Goal and resulting behaviour**

- Admin behaviour is unchanged: an Admin may soft-delete any unpublished,
  non-fixed item; fixed collections return `409 invalid_state`, category
  references return `409 category_in_use`, a published pointer returns `409
  invalid_state`, and missing/soft-deleted items return `404 not_found`.
- Editor (owner-confirmed strict branch): the DELETE route accepts
  `require_staff` and the workflow allows soft delete only when the item is
  non-fixed, unpublished, not in review (`draft_state == "draft"`) and
  `created_by_user_id == actor.id`. A successful delete returns `204`, writes
  `content.delete` with the actor, and retains versions as today.
- Refusals for Editors: fixed, published or `in_review` → `409 invalid_state`;
  another Editor’s item or a null creator → `403 forbidden`; referenced
  category → `409 category_in_use`; missing/already deleted → `404 not_found`;
  the existing `aal1`/anonymous checks still return `403 mfa_required` / `401`.
  Keep validation order explicit in the service and test it: fixed state and
  ownership/role checks must not let an Editor bypass category references or
  delete a seeded fixed item. Preserve Admin response precedence where it
  already has tests.
- Add `created_by: UserSummary | null` to `ContentItemSummary` (inherited by
  `ContentItemDetail`) and hydrate it from identity `created_by_user_id` in
  `content/records.py`, including the user lookup. `draft.created_by` remains
  the version author and is not used for ownership.

**Placement and seams**

- `Backend/app/features/content/router.py` stays thin: replace `require_admin`
  with `require_staff` on DELETE and update the route docstring; the router
  must not contain ownership or state rules.
- `Backend/app/features/content/workflow.py` owns the complete delete mutation
  and audit row, including the role/ownership/state policy. Use the existing
  `adapter.fixed`, `adapter.rules` / `invariants.validate_delete` and
  `item.published_version_id` facts; do not duplicate category-reference SQL in
  the router or a new module.
- `Backend/app/features/content/records.py` owns hydration of `created_by`
  (add `created_by_user_id` to the user map for `item_summaries` and
  `build_detail`); `content/schemas.py` owns the response field; OpenAPI mirrors
  it. No collection adapter changes are expected; `content/admin_contract.py` /
  `docs/content-collections.json` do not change because fixed/ordered facts are
  unchanged. Generated frontend types must be regenerated.
- Frontend harness is presentation only: use the item’s `created_by.id` and
  `profileId` (already passed by the content editor page) in a shared pure
  helper or the view; never rely on hiding the button as security. `canRole`
  alone cannot express ownership. Keep the action shell and FastAPI
  authoritative.
- The owner confirmed the strict own-drafts-only branch; the “any unpublished
  draft” alternative was not implemented.

**Likely files**

- Backend: `Backend/app/features/content/{router,workflow,records,schemas}.py`;
  tests `Backend/tests/test_admin_content.py`,
  `Backend/tests/test_admin_collections_services.py`,
  `Backend/tests/test_openapi_contract.py` (and helper fixtures in
  `Backend/tests/admin_collections_helpers.py` if needed).
- Contract/docs: `Backend/docs/openapi.yaml` (DELETE role/description and
  `created_by` schema property), `Backend/docs/api.md` (§2.2, §3, §4.5
  endpoint/collection notes), `Backend/docs/backend.md` (role matrix, endpoint
  catalogue, soft-delete/role/error sections), `Backend/docs/design.md` (§5.4
  and permission note), `Backend/docs/security-review.md` and
  `Backend/docs/deployment.md` role statements, `Backend/docs/plan.md` P4.9
  wording if touched, and `Backend/docs/README.md` counts/status at the end.
- Frontend harness: generated `Frontend/src/lib/api/schema.d.ts` (via
  `pnpm api:generate`), `Frontend/src/lib/admin/collections.ts` (and test if a
  helper is added), `Frontend/src/components/admin/content-editor-view.tsx`,
  `Frontend/src/components/admin/content-editor-view.test.tsx`,
  `Frontend/src/test/admin.ts`, `Frontend/src/app/admin/(protected)/content/[collection]/[id]/page.tsx`
  only if the existing props need adjustment (it already passes `profileId` and
  `deleteAction`). Update role statements in `Frontend/AGENTS.md`,
  `Frontend/docs/plan.md` and `Frontend/README.md` if they describe delete as
  Admin-only. `Frontend/src/lib/admin/action-state.ts` and
  `src/lib/api/services/admin-content.ts` need no new endpoint or action shell.

**Contract and docs updates**

- OpenAPI: set DELETE `x-required-role` to `Editor/Admin`, describe owner +
  draft-state rules and existing fixed/category/published refusals, document
  `created_by` on `ContentItemSummary`, keep 401/403/404/409 responses.
- Narrative docs: split the permission matrix row so “publish/unpublish/rollback”
  stays Admin and “delete content” is Admin plus own-draft Editor; update error
  descriptions for `forbidden` (role/ownership) and `invalid_state` (state
  conflicts including review/fixed/published); state that the UI hides delete
  for non-owners but FastAPI is authoritative; keep `docs/api.md` and
  `docs/openapi.yaml` in step in the same commit.

**Test matrix**

- Backend positive: Editor deletes own created draft (FAQ/service/category
  where applicable) → `204`, soft-deleted, audit `content.delete` actor and item
  key only, no payload copy; Admin deletes any Editor-created or Admin-created
  unpublished draft → `204`; own draft with no `published_version_id` and
  `draft_state == draft` succeeds.
- Backend negative/role: another Editor’s draft → `403 forbidden`;
  `created_by_user_id` null → `403 forbidden`; fixed collection (page section,
  legal page, site settings) → `409 invalid_state` for both roles; published
  item (own or other) → `409 invalid_state`; own item `in_review` → `409
  invalid_state`; category referenced by any service/project version → `409
  category_in_use`; missing/already soft-deleted → `404`; `aal1` → `403
  mfa_required`; anonymous → `401`.
- Backend data/contract: list and detail responses include `created_by` and
  `updated_by` with correct identities; `ContentItemSummary` / OpenAPI contract
  test enforces the field; existing admin-only contract allow-list is updated
  for content DELETE while publish/unpublish/rollback/order remain Admin; OpenAPI
  validator and contract tests pass.
- Frontend harness: Admin still sees Delete for eligible items; Editor sees
  Delete for own unreviewed draft; Editor sees refusal explanation and no button
  for another owner, null creator, `in_review`, published or fixed item; type
  fixtures updated with `created_by`; action tests confirm typed endpoint call.
  Run `pnpm test`, `pnpm typecheck`, `pnpm lint`, `pnpm api:check`.

**Commit and dependencies**

- One coherent commit (backend + OpenAPI + docs + generated types + harness)
  is simplest; if splitting, backend/contract/docs/generated types first, then
  harness UI/tests. Independent of B2/B4; do before P5 to reduce edits in
  `content` files. No schema migration or `alembic check` model change.

### B2 — Staff display name editing

**Goal and resulting behaviour**

- `PATCH /api/v1/admin/users/{id}` accepts an optional `name` alongside `role`
  and `disabled` (`extra="forbid"`; at least one field required). The name is
  trimmed, must be non-empty, rejects ASCII control characters and accepts
  normal Unicode, matching `validate_display_name` and the existing invite rule;
  use the existing `min_length=1, max_length=200` bound consistent with
  `InviteCreate` (or an equivalent shared bounded display-name type).
- On an actual change, update `public.users.name` in the same transaction as
  any role/disabled change, set `updated_at` through the existing model
  behaviour, and write one append-only audit row. A no-op name (same trimmed
  value) writes no audit row. A combined PATCH writes separate deterministic
  audit rows for each changed field and commits once; the last-Admin guard still
  applies only to role/disabled, never to a name-only change. Unknown profile
  remains `404`; invalid body/name remains `422 validation_error` with field
  errors; role/aal2 refusals remain unchanged.
- Audit action proposal: `user.name_change`, summary “Staff display name
  changed.”, `entity_type="user"`, `entity_id=profile.id`,
  `actor_user_id=actor.id`, and empty `changes` (`{}`) — no old or new names,
  no email, no token. Names are personal data; do not copy them into `summary`
  or `changes`. Add `user.name_change` to the audit action vocabulary in
  `docs/api.md` and related docs; the audit read returns only metadata.

**Placement and seams**

- `Backend/app/core/validation.py` remains the single owner of display-name
  validation; `users/schemas.py` reuses it for `UserPatch` (as `InviteCreate`
  already does). Prefer a small shared Pydantic-compatible validator/annotated
  type here if both schemas would otherwise duplicate the field constraints; do
  not invent a new validation rule.
- `Backend/app/features/users/service.py` owns the profile update and audit
  write; `users/router.py` stays thin and passes `payload.name` through;
  `users/summary.py`/dashboard needs no change (it reads `User.name` already).
  No auth/JWT or Supabase user-metadata update: `public.users.name` is the
  application display profile; `POST /auth/session` must continue not to copy
  `name` from `user_metadata`.
- Frontend harness: add a name field/form and server action using the existing
  `runAdminAction` shell and typed `updateUser` service; `UpdateUserBody` comes
  from the regenerated OpenAPI schema. FastAPI validation errors are rendered by
  the existing issue mapper; no client duplicate of the name rule.

**Likely files**

- Backend: `Backend/app/features/users/{schemas,service,router}.py`; tests
  `Backend/tests/test_admin_users.py`, `Backend/tests/test_openapi_contract.py`;
  optional `Backend/tests/test_audit_write_redaction.py` if adding a redaction
  regression; no model or migration change.
- Contract/docs: `Backend/docs/openapi.yaml` (`UserPatch.name`, PATCH summary),
  `Backend/docs/api.md` §4.10 and audit vocabulary, `Backend/docs/backend.md`
  user lifecycle/endpoint/audit sections, `Backend/docs/design.md` §5.4 Users
  screen, `Backend/docs/schema.md` Authentication profile note if needed,
  `Backend/docs/plan.md` P1.5 wording if touched, `Backend/docs/README.md`
  counts/status at the end.
- Frontend harness: generated `Frontend/src/lib/api/schema.d.ts`,
  `Frontend/src/app/admin/(protected)/users/actions.ts`,
  `Frontend/src/app/admin/(protected)/users/page.tsx`,
  `Frontend/src/components/admin/users-view.tsx`,
  `Frontend/src/components/admin/users-view.test.tsx`,
  `Frontend/src/lib/admin/service-action-routes.test.ts`,
  `Frontend/src/lib/api/services/users.ts` doc comment, and Users-screen
  statements in `Frontend/README.md` / `Frontend/docs/plan.md` if needed.

**Contract and docs updates**

- OpenAPI `UserPatch` adds `name` with `minLength: 1`, `maxLength: 200` and the
  trim/control-character/Unicode description; PATCH summary mentions role, name
  or disable; no new path or method (service coverage count stays 53).
- Document the name rule, no-op behaviour, `user.name_change` metadata-only
  audit, and that names are never in audit `summary`/`changes`. Keep
  OpenAPI, `api.md` and `backend.md` in the same commit; regenerate
  `schema.d.ts` and run `pnpm api:generate`.

**Test matrix**

- Backend: Admin renames another staff profile (`200`, response `name` and
  `updated_at` updated, stored `users.name` changed); name trim and Unicode
  accepted; blank/whitespace-only, control characters (NUL, CR/LF, TAB, DEL) and
  over-200-character values → `422 validation_error` fields.name; wrong types
  and empty body / unknown extra fields → `422`; no-op name and repeated rename
  → `200` with no new audit row; combined `{role, name, disabled}` writes all
  intended changes and audit rows once, preserving last-Admin and Supabase
  ban/revoke behaviour; Editor/aal1/anonymous/unknown profile outcomes unchanged;
  audit row action `user.name_change`, summary/changes contain no old or new
  name or email (assert both values absent from full audit row and API read).
- OpenAPI contract: UserPatch properties include `name`, min/max bounds, PATCH
  summary/description updated; validator passes.
- Frontend: Users view renders name input/action for each staff row (or per
  profile), submits `{name}` through typed `updateUser`, shows success and
  backend `422` field errors, keeps role/disable/reset actions; action tests
  cover happy and validation/error states; typecheck/lint/api:check pass.

**Commit and dependencies**

- One commit including backend, contract, docs, generated types and harness.
  Independent of B1/B4/index work; do first if desired because it touches no
  content/media modules.

### B4 — Editor deletion of own unreferenced media

**Goal and resulting behaviour**

- Change `DELETE /api/v1/admin/media/{id}` to use `require_staff`; keep the
  `media.lifecycle.delete_media` lock and reference checks as the single owner.
  After loading and locking the live row (`deleted_at IS NULL`, `FOR UPDATE`):
  missing/already deleted → `404 not_found`; if `actor.role != "Admin"`:
  `media.uploader_user_id != actor.id` (including null) → `403 forbidden`;
  then `media_is_referenced` → `409 media_in_use`; otherwise set
  `deleted_at`, write `media.delete` audit metadata (visibility only, as today)
  and commit. Admin keeps the existing path for any live unreferenced media,
  including null/different uploader rows. The approval-evidence trigger,
  `FOR SHARE` reference inserts, category/content guards and storage behaviour
  are untouched; no object is deleted by this soft delete.
- The existing `MediaOut.uploader` (`UserSummary | null`) is sufficient for the
  harness: pass `profileId` into `MediaDetailView` and allow Delete for Admin,
  or for Editor only when `media.uploader?.id === profileId` (null uploader
  never matches). Update `MediaLibraryView` copy/badge so it no longer claims
  deletion is Admin-only; explain `media_in_use` and ownership. Keep the
  confirmation checkbox and backend-authoritative wording.

**Placement and seams**

- `Backend/app/features/media/router.py` stays thin: change the dependency to
  `require_staff` and update the route docstring; no role rule in the router.
- `Backend/app/features/media/lifecycle.py` owns the complete delete rule
  (ownership + locks + reference map + audit). Use `media.references.media_is_referenced`
  and its single `MEDIA_REFERENCE_MAP`; do not duplicate reference queries or
  change collection declarations. `media/queries.py`, `responses.py` and
  `schemas.py` need no shape change; no model/migration change.
- Frontend `MediaDetailView` presentation receives `profileId` from the
  existing page (`getAdminAccess` already provides it); `deleteMediaAction`
  stays the same input adapter through the action shell. Do not add role checks
  to browser security claims; hiding is UI only.
- The implementation updated the `Frontend/AGENTS.md` role rule and the harness
  detail/library views to mirror own-upload deletion; hiding the control
  remains UI-only and FastAPI stays authoritative.

**Likely files**

- Backend: `Backend/app/features/media/{router,lifecycle}.py`; tests
  `Backend/tests/test_admin_media_delete.py`,
  `Backend/tests/test_openapi_contract.py` (remove media DELETE from Admin-only
  list and assert `Editor/Admin`), keep `tests/test_media_lifecycle_contract.py`
  and existing reference/visibility tests.
- Contract/docs: `Backend/docs/openapi.yaml` (DELETE role and description
  including uploader/ownership and `media_in_use`), `Backend/docs/api.md`
  (§2.2 permission matrix, §3 forbidden/media_in_use wording, §4.8 media
  endpoint/prose), `Backend/docs/backend.md` (role matrix, media endpoint and
  soft-delete prose), `Backend/docs/design.md` (§5.4 permission statement and
  media module note), `Backend/docs/security-review.md` and
  `Backend/docs/deployment.md` role statements, `Backend/docs/README.md`
  counts/status at the end.
- Frontend harness: generated types need `pnpm api:check` (no shape change
  expected), `Frontend/src/app/admin/(protected)/media/[id]/page.tsx`,
  `Frontend/src/components/admin/{media-detail-view,media-library-view}.tsx`,
  tests `media-detail-view.test.tsx` and `media-library-view.test.tsx`,
  `Frontend/src/test/admin.ts` if uploader fixtures need profile ids, plus
  `Frontend/README.md` / `Frontend/docs/plan.md` media role wording.

**Test matrix**

- Backend role/ownership: Editor uploads then deletes own unreferenced public
  media → `204`, row soft-deleted, `media.delete` audit metadata only; Editor
  deletes own unreferenced private media → `204`; Editor deleting another
  Editor/Admin’s unreferenced media → `403 forbidden`; Editor deleting a media
  row with `uploader_user_id NULL` → `403 forbidden`; Admin deletes another
  user’s and null-uploader unreferenced media → `204`; Admin deleting any
  referenced media → `409 media_in_use` (existing reference cases retained).
- Backend state/guards: Editor’s own media referenced as approval evidence,
  project media, proof version, service icon, product cover, page-section
  payload or site SEO social image → `409 media_in_use` and stays live;
  missing/already soft-deleted → `404` for both roles; `aal1` → `403
  mfa_required`; anonymous → `401`; existing `FOR UPDATE`/`FOR SHARE` race and
  storage visibility tests stay green; audit contains no object key, filename
  or alt text.
- Contract/frontend: OpenAPI contract asserts DELETE role and 409 response;
  harness detail shows Delete for Admin and Editor owning uploader, hides and
  explains for Editor with other/null uploader; library copy no longer says
  Admin-only; confirmation still required; action route tests unchanged/typed.

**Commit and dependencies**

- One commit including backend, contract, docs, generated types and harness.
  Independent of B1/B2; coordinate only with P1 because both touch
  `app/db/models/operations.py` (different index/attribute lines).

### P1 / P3 / P4 — One index migration

**Goal and resulting behaviour**

- Add one new Alembic revision with `down_revision = "b4e7c2a9d1f5"`, creating
  eight indexes and leaving all existing indexes and guards intact. No query
  result or API shape changes; this is a pure index addition with a reversible
  downgrade. Never edit an applied migration and never touch hosted development
  Supabase.
- New indexes:
  - `ix_media_live_created_at` on `media (created_at DESC, id DESC) WHERE
    deleted_at IS NULL` (P1).
  - `ix_enquiries_created_at` on `enquiries (created_at DESC, id DESC)` (P3).
  - For each of `faqs`, `products`, `projects`, `proof_items`,
    `service_categories`, `services`: `ix_<table>_live_order` on `(published_sort_order, id) WHERE deleted_at IS NULL` (P4), keeping
    each existing `ix_<table>_published_order (published_sort_order) WHERE
    published_version_id IS NOT NULL AND deleted_at IS NULL`.
- Exact model declarations:
  - `Backend/app/db/models/common.py` `ordered_identity_args`: add
    `Index(f"ix_{table}_live_order", "published_sort_order", "id",
    postgresql_where=text("deleted_at IS NULL"))` alongside the existing
    `ix_{table}_published_order`.
  - `Backend/app/db/models/operations.py` `Media.__table_args__`: add
    `Index("ix_media_live_created_at", desc("created_at"), desc("id"),
    postgresql_where=text("deleted_at IS NULL"))`.
  - `Enquiry.__table_args__`: add
    `Index("ix_enquiries_created_at", desc("created_at"), desc("id"))`.
  - Mirror these in the new migration with explicit `postgresql_where` and
    `postgresql_ops` descending options (matching the existing
    `ix_enquiries_status_created_at` migration style), so `uv run alembic
    check` reports no drift.
- Keep existing public partial indexes; do not drop or rename them. Indexes
  cover the default admin lists; filtered lists use existing filters/indexes as
  before. No claim of latency or query-plan improvement is made without local
  evidence; the motivation is the documented ordering shape.

**Placement and seams**

- SQLAlchemy models remain the single metadata owner of index declarations;
  shared `ordered_identity_args` owns the six ordered-table index in one place.
  The migration is a reversible mirror generated/checked against metadata;
  `docs/schema.md` remains the schema contract and lists every index per table.
  No feature service or router changes.
- Update schema and documentation counts/head references only after the
  revision ID is generated: `docs/schema.md` per-table `INDEX` lines and
  revisions paragraph, `docs/backend.md` migrations table/head, `docs/design.md`
  migration count, `docs/README.md` schema/head status, `Backend/README.md`
  revision count/head, and current-head checks in `docs/deployment.md`.
  Leave historical evidence rows in `docs/security-review.md`/`docs/plan.md`
  alone unless they claim the current head; check with grep for
  `b4e7c2a9d1f5` and “five revisions”.

**Likely files**

- Backend: `Backend/app/db/models/common.py`,
  `Backend/app/db/models/operations.py`, new
  `Backend/migrations/versions/<new_revision>_add_followup_indexes.py`; add a
  schema invariant test in `Backend/tests/test_invariants.py` checking the
  eight index names, columns and partial predicates (and that the six public
  partial indexes remain).
- Docs: `Backend/docs/schema.md`, `Backend/docs/backend.md`,
  `Backend/docs/design.md`, `Backend/docs/README.md`, `Backend/docs/plan.md`
  (P0.2 head if updated), `Backend/docs/deployment.md` current-head lines,
  `Backend/README.md`. No OpenAPI change.

**Test matrix and migration checks**

- `uv run alembic check` clean after `upgrade head`; `alembic current` shows the
  new revision; new index test confirms definitions; existing invariant/RLS
  tests remain green; existing admin page tests remain green.
- Local-only migration round trip: on Docker `localhost:5432`, downgrade the new
  revision (`uv run alembic downgrade -1` or explicit revision), verify the
  eight indexes are gone and old indexes remain, then `uv run alembic upgrade
  head` and `alembic check`. Never run migration commands against the hosted
  development Supabase or any non-local database; override `.env` with the
  documented local Docker URL when verifying.

**Commit and dependencies**

- One commit for model metadata + new migration + schema/docs updates + index
  test. Independent of B1/B2/B4, but land before P5 so the ordered keyset query
  has its index. Run before P5 in commit order.

### P5 — Keyset pagination for content lists

**Goal and resulting behaviour**

- Replace offset paging in `GET /api/v1/admin/content/{collection}` with
  keyset paging over each collection’s declared admin order. Response shape
  stays `{items, next_cursor}` and `next_cursor` stays opaque; a final page has
  `next_cursor: null`; invalid/tampered/wrong-shape cursors return `422
  validation_error` with `fields.cursor` (same convention as the existing
  timestamp cursors).
- Declared orders, matching current behaviour:
  - ordered collections (`faqs`, `products`, `projects`, `proof_items`,
    `service-categories`, `services`): `(published_sort_order, id)` ascending;
  - fixed `page-sections`: `(position, id)` ascending;
  - fixed `legal-pages`: fixed rank `privacy=0, cookies=1, terms=2,
    accessibility=3, else=4` then `id` ascending (preserve the current
    `case` expression rather than changing visible order);
  - fixed `site-settings`: `(settings_key, id)` ascending;
  - `BaseAdapter` keeps the `(id,)` default fallback for a future unordered
    adapter.
  The current keyset predicate must use the same columns/expressions as the
  `ORDER BY`, with `id` as the final tie-breaker, and must be applied after the
  existing status/search/category/kind filters.
- `content/workflow.order_content` continues to return the collection in the
  same declared order; use the shared declaration there too so ordering cannot
  drift.
- Remove `encode_offset_cursor` / `decode_offset_cursor` from
  `Backend/app/core/pagination.py` when no caller remains (verified currently
  only `content/queries.py` uses them). Keep `encode_cursor` / `decode_cursor`
  for the existing `(created_at DESC, id DESC)` lists and versions.

**Placement and seams**

- Extend the content collection declaration seam
  (`Backend/app/features/content/collections/base.py` and the three fixed
  adapters) with one small order declaration (SQLAlchemy order
  expressions/columns plus a typed way to read and validate the cursor key from
  an identity row, for example a frozen `ListOrder` descriptor). Ordered
  collections inherit `(published_sort_order, id)`; fixed adapters declare the
  order they already override. `CollectionAdapter`/`BaseAdapter` remain the
  owner of collection-specific order facts; no collection-name branch in
  `content/queries.py`.
- `Backend/app/core/pagination.py` owns the opaque keyset cursor codec (for
  example base64url JSON `{"order": [...], "id": "<uuid>"}` with explicit scalar
  type/arity validation and the standard cursor `422` error). The codec is
  feature-neutral; the adapter supplies expected key types. No offset/keyset
  fallback and no ad-hoc parsing in routers.
- `Backend/app/features/content/queries.py` is the read interface: build
  `ORDER BY` from the adapter declaration, apply the lexicographic keyset
  predicate (`>`, including the id tie-break), fetch `limit + 1` and encode the
  last row’s key. Leave `list_versions` on the existing timestamp cursor and
  `ContentVersionList` shape unchanged. `content/records.py` hydration is
  untouched; schemas/response shapes unchanged.
- Frontend harness needs no code change because `next_cursor` is already
  opaque and forwarded by the content list UI; still run generated-type drift
  checks (`pnpm api:check`) because OpenAPI parameter descriptions change.

**Contract and docs updates**

- `Backend/docs/openapi.yaml` `Cursor` parameter: add a clear description that
  it is an opaque keyset cursor returned as `next_cursor`, passed back
  unchanged for the same endpoint/filters/order, not an offset; keep the schema
  type `string` and all response schemas unchanged.
- `Backend/docs/api.md`: content list notes state keyset paging in the
  collection’s declared admin order (ordered by `published_sort_order, id`;
  fixed collection orders as above), `next_cursor` opaque, invalid cursor
  `422 validation_error` on `cursor`. Update `backend.md` §5 conventions and
  content endpoint catalogue, and `design.md` pagination note; mention keyset
  replaces offset for content lists. No schema doc change beyond the P4 index.

**Test matrix**

- Backend positive: paged list with `limit` smaller than row count across an
  ordered collection (e.g. FAQs/services created with known sort order) returns
  concatenated pages equal to the full ordered list, no duplicates/gaps, correct
  `(published_sort_order, id)` ordering; ties on sort order resolve by id;
  drafts (null `published_version_id`) are included; last page
  `next_cursor == null`. Fixed `page-sections` paging preserves `position` order
  (existing test must remain green with keyset cursor); fixed `legal-pages`
  paging preserves privacy/cookies/terms/accessibility order; `site-settings`
  works. Filters (`status`, `q`, `category_id`, `kind`) combine with keyset
  paging and preserve results.
- Backend negative: invalid base64/JSON, wrong arity/type, missing id or
  malformed UUID cursor → `422 validation_error` with `fields.cursor`; cursor
  shape from a different declared order is rejected; empty collection returns
  `[]`, `next_cursor: null`; `limit` bounds unchanged (1–100, default 20).
- Regression/contract: `content/workflow.order_content` returned order matches
  list order; existing offset helpers have no remaining references and are
  removed; `test_openapi_contract.py`/validator pass; no schema migration for
  P5 itself and `alembic check` remains clean.
- Frontend: no UI change; run `pnpm test`, `pnpm typecheck`, `pnpm lint`,
  `pnpm api:check` (and `pnpm api:generate` if the Cursor description changes
  generated output; commit if changed).

**Commit and dependencies**

- Land after P4/P1/P3 index commit so the ordered `(published_sort_order, id)`
  query is index-backed. One commit with adapter descriptor, cursor codec,
  queries/workflow, tests, OpenAPI description and docs. B1 can precede P5 to
  avoid concurrent edits in `content` files; otherwise coordinate merge.

### Commit slicing and order (as executed)

Executed on `prabesh-00` in this order, with no push, amend, rebase or
force-push:

1. **B2 — staff display name:** `6e59ea7` — `Allow Admin to edit staff display names` (backend, contract, docs, generated types and harness).
2. **B1 — Editor own-draft deletion:** `7e247c4` — `Allow Editors to delete their own drafts` (backend, contract, docs, generated types and harness).
3. **B4 — Editor own-media deletion:** `78915e1` — `Allow Editors to delete their own media` (backend, contract, docs, generated types and harness).
4. **P1/P3/P4 — one index migration:** `014b18f` — `Add follow-up indexes for admin list reads`, revision `f849fbbed994` with `down_revision = "b4e7c2a9d1f5"` (models, migration, schema docs and index test; no OpenAPI change).
5. **P5 — content keyset pagination:** `3bda722` — `Use keyset pagination for admin content lists` (adapter order descriptor, pagination codec, queries/workflow, tests, OpenAPI and docs).
6. **Docs consistency pass:** this docs-only refresh of suite counts/status, migration head references, old-path drift and the `plan.md` dashboard checkbox; no code, OpenAPI or schema changes.
7. **Review fixes:** `39d8a9e` — `Address review findings on backend follow-ups` (shared 403 description, display-name trim before bounds with two regression tests, legal rank CASE reuse, published-delete refusal helper, stale module path and audit-ordering test flake; generated types refreshed).

Each workstream kept its OpenAPI, `api.md` and affected narrative docs in the
same commit as its code; `schema.md` + revision + `alembic check` stayed in the
P1/P3/P4 commit. Generated frontend files (`src/lib/api/schema.d.ts` and, only
if collection declarations change, `src/lib/admin/collection-model.generated.ts`)
were regenerated and committed with the contract changes when they changed.

### Per-workstream verification commands

Run focused checks while working, then the full suites below before reporting.
From `Backend/` unless marked otherwise:

| Workstream | Focused commands |
| --- | --- |
| B1 | `uv run pytest -q tests/test_admin_content.py tests/test_admin_collections_services.py tests/test_openapi_contract.py`, `uv run openapi-spec-validator docs/openapi.yaml`, `uv run alembic check`; from `Frontend/`: `pnpm api:generate` (if the generated types changed), `pnpm api:check`, `pnpm test`, `pnpm typecheck`, `pnpm lint`. |
| B2 | `uv run pytest -q tests/test_admin_users.py tests/test_openapi_contract.py`, `uv run openapi-spec-validator docs/openapi.yaml`, `uv run alembic check`; from `Frontend/`: `pnpm api:generate`, `pnpm api:check`, `pnpm test`, `pnpm typecheck`, `pnpm lint`. |
| B4 | `uv run pytest -q tests/test_admin_media_delete.py tests/test_admin_media_queries.py tests/test_admin_media_visibility.py tests/test_openapi_contract.py`, `uv run openapi-spec-validator docs/openapi.yaml`, `uv run alembic check`; from `Frontend/`: `pnpm api:check`, `pnpm test`, `pnpm typecheck`, `pnpm lint`. |
| P1/P3/P4 | `uv run alembic upgrade head`, `uv run alembic check`, `uv run pytest -q tests/test_invariants.py`, full `uv run pytest -q`, plus the local upgrade/downgrade round trip below. |
| P5 | `uv run pytest -q tests/test_admin_content.py tests/test_admin_collections_services.py tests/test_admin_collections_legal_settings.py tests/test_openapi_contract.py`, full `uv run pytest -q`, `uv run openapi-spec-validator docs/openapi.yaml`, `uv run alembic check`; from `Frontend/`: `pnpm api:generate` if needed, `pnpm api:check`, `pnpm test`, `pnpm typecheck`, `pnpm lint`. |

### Overall verification

From `Backend/` (local Docker PostgreSQL only; never point these at hosted
development Supabase):

```bash
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run alembic check
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run openapi-spec-validator docs/openapi.yaml
```

For the index workstream, verify the round trip against the local Docker
database with explicit local URLs rather than `.env`:

```bash
# Example: replace <new_revision> with the generated revision id.
DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
MIGRATION_DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
uv run alembic upgrade head
# downgrade one revision, confirm dropped indexes, then upgrade again
DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
MIGRATION_DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
uv run alembic downgrade -1
DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
MIGRATION_DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
uv run alembic upgrade head
DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
MIGRATION_DATABASE_URL=postgresql+asyncpg://leafclutch:leafclutch@localhost:5432/leafclutch \
uv run alembic check
```

From `Frontend/` (for B1/B2/B4 and the final contract drift check):

```bash
pnpm install
pnpm api:generate   # after an OpenAPI change; commit generated output
pnpm api:check
pnpm test
pnpm typecheck
pnpm lint
```

Documentation-only changes (including this assessment) need at least:

```bash
cd Backend
uv run openapi-spec-validator docs/openapi.yaml
uv run pytest -q          # when the local Docker database is available
```

Never run `seed_dev.py --yes` or any Alembic command against the hosted
development project for these checks; do not print or commit secrets.
