# PR-REV-001 implementation plan

Scope: the four items in [`pr-review.md`](pr-review.md). No other findings are
in scope.

Target branch: `prabesh-followups`, stacked on `prabesh-backend` at `1f9010a`
until the backend PR merges, then rebased onto `main`. Nothing is pushed until
the owner says so.

## PR-REV-001.1 — BFF visitor IP for the enquiry limit

### Problem

`app/api/routes/enquiries.py` derives the limiter key from `CF-Connecting-IP`
when present, otherwise from the socket peer. The header is trusted without
proof, and behind the Next.js BFF the socket peer is the BFF itself. Every
enquiry therefore shares one IP bucket: after three enquiries in ten minutes,
every visitor is blocked. The per-email bucket still works, but the IP bucket is
both ineffective per visitor and a site-wide denial of service.

### Change

- Add a `require_client_ip` dependency in `app/api/deps.py`. It depends on the
  existing `require_bff_secret` (`X-BFF-Secret`, constant-time compare) and
  reads the visitor IP from `X-Client-IP`.
- Validate the value with `ipaddress.ip_address`, reject non-IP values and
  values over 64 characters, and return the canonical `str(ip)`.
- Use that value as `source_ip` in `app/api/routes/enquiries.py`. Delete the
  unauthenticated `CF-Connecting-IP` fallback and update the `client_ip`
  docstring so the trust boundary is explicit.
- Fail closed: `BFF_SHARED_SECRET` unset → `503 dependency_unavailable`;
  missing or wrong `X-BFF-Secret` → `401 unauthorized`; missing or invalid
  `X-Client-IP` → `400 invalid_client_ip`.
- The IP stays limiter-only. It is never stored, logged, audited or put in an
  email.

### Contract and docs

- `docs/openapi.yaml`: add `X-BFF-Secret` and `X-Client-IP` request headers to
  `POST /api/v1/public/enquiries`, plus the `400`, `401` and `503` responses.
- `docs/api.md`: state that the BFF is the only caller of the enquiry route,
  that FastAPI does not trust `CF-Connecting-IP` directly, and that the limits
  are 3 per 10 minutes per visitor IP and 10 per 24 hours per hashed email.
- `docs/deployment.md` section 4.4: the BFF takes the visitor IP from
  Cloudflare's `CF-Connecting-IP` at its own edge, never from a browser header,
  overwrites `X-Client-IP`, and sends `X-BFF-Secret`.
- `docs/adr/0010-bff-client-ip-trust.md`: the trust boundary, the fail-closed
  rule, and why the in-process limiter is still single-worker (D-RATE-LIMIT).

### Tests

Extend `tests/test_enquiries_public.py` and `tests/enquiry_helpers.py`:

- Two different `X-Client-IP` values behind one BFF get separate buckets.
- One `X-Client-IP` across two socket peers shares one bucket.
- Missing or wrong `X-BFF-Secret` is `401`.
- Missing or invalid `X-Client-IP` is `400` with `invalid_client_ip`.
- A spoofed `CF-Connecting-IP` without the secret is `401`, not trusted.
- IPv6 is accepted and canonicalised.

### Acceptance

The new tests pass; the existing enquiry tests send the headers; the contract
test and OpenAPI validator pass; no schema change and `alembic check` is clean.

## PR-REV-001.2 — Dev seed with sample content

### Goal

A repeatable full demo dataset on the dev database so the public site and the
admin panel can be exercised without hand-entry.

### Change

- Add `scripts/seed_dev.py`, run from `Backend/` with
  `uv run python -m scripts.seed_dev`. Reuse the Supabase Admin helpers in
  `scripts/create_admin.py` (`admin_api_settings`, `admin_headers`,
  `create_supabase_user`); extract them into a small shared module if importing
  a script is awkward.
- Guards: require `APP_ENV=development`; compare the database host with an
  allow-list derived from the dev project; refuse anything else; `--yes` for
  non-interactive use; `--reset` deletes only rows carrying the seed marker.
  Never print the database URL or a secret.
- Dataset: published site settings; the ten landing sections; categories;
  services with icons; projects; proof items (figure, testimonial, client
  logo); FAQ; the four legal pages; unpublished placeholder products; one draft
  version for the review UI.
- Approvals: active and unexpired. Legal pages need an author and a different
  approver. Create or reuse a dev Editor (`seed.editor@leafclutch.test`) through
  the Supabase Admin API; no password printed. Optional
  `SEED_EDITOR_PASSWORD`; otherwise generate one and print only a reset
  instruction. Use the existing Admin as the approver; stop with clear
  instructions if no Admin exists.
- Media: generate placeholder images with a visible "Sample" mark, upload to
  the public bucket with deterministic keys, and insert the matching media
  rows. No real logos, people, figures or testimonials.
- Idempotency: deterministic UUIDv5 ids and `sample-` slugs; a second run skips
  existing seed content; `--reset` removes only seed rows.
- Reset detail (1 December 2026): versions and `project_media` are append-only by
  database design, so reset cannot delete them. It hard-deletes seed approvals,
  clears every pointer that still names a seed version, restores the
  fixed-identity pointers recorded before the first apply, and soft-deletes seed
  identities and media. Category identities stay live but unpublished because
  immutable service and project versions reference them. Previous fixed pointers
  are stored in one `development.seed` audit row (ids only); a pointer is
  restored only when it still names a seed version, so later manual publishing is
  never overwritten. Non-seed rows and staff are never deleted.
- Docs: a dev-seed section in `docs/backend.md`, the command in
  `docs/README.md`, and the optional `SEED_EDITOR_PASSWORD` in `.env.example`.

### Tests

- The seed refuses production and a non-dev host.
- The content builder is deterministic (same ids on a second run).
- A second run is a no-op; `--reset` removes only seed rows.

The full run is proved on the dev project: public reads return the sample
content and approved items, the admin lists the drafts, and `--reset` restores
the database.

### Acceptance

The dataset exists on dev; the public endpoints return the sample content and
only approved items; the admin lists the drafts; the guards refuse production;
`uv run pytest -q` stays green.

## PR-REV-001.3 — Rakesh access to the dev Supabase

### Goal

Rakesh can inspect and work with the dev Supabase project as a Developer.

### Steps

1. Supabase dashboard → the dev organisation → Team → Invite member → Rakesh's
   work email → role **Developer**.
2. Confirm he can open the project, the SQL editor and Storage.
3. Confirm he has no access to staging or production; the dev project holds
   test data only.
4. Record the date and his confirmation in this plan. Do not record credentials.
5. Note that this is project access, not an admin-app role. If he needs the
   admin panel, that is a separate Editor or Admin invite through the app.

### Pending human action — 1 December 2026

Status: **pending owner confirmation**. No dashboard invite has been sent, no
user has been created for Rakesh and no confirmation is recorded. The owner must
do these steps and then update this section; the seed and the API cannot grant
dashboard access.

- [ ] In the Supabase dashboard, open the **dev** organisation → **Team** →
      **Invite member**.
- [ ] Enter Rakesh's work email. The address stays in the dashboard; do not add
      it to this repository, a log, a ticket or an audit row.
- [ ] Choose the **Developer** role (not Owner, Administrator or a database
      role) and send the invite.
- [ ] Confirm the Team list shows the invitation as pending.
- [ ] After Rakesh accepts, confirm he can open the dev project, the SQL editor
      and Storage.
- [ ] Confirm the organisation/team list shows no access to staging or
      production, and that only test data is in the dev project.
- [ ] Record the confirmation date and result here. Do not record a password,
      token, key, connection string or raw email address.
- [ ] If Rakesh also needs the admin panel, send a separate app invite with the
      Editor or Admin role; Supabase dashboard access alone does not grant an
      application role.

### Acceptance

Rakesh can open the dev project and its SQL editor and Storage; the access is
recorded; no production access and no credentials in the repository or logs.

## PR-REV-001.4 — SEO social image URL

### Goal

Public readers get a ready-to-use social image URL, not only the media id.

### Change

- Add a public-only `PublicSEODefaults(SEODefaults)` model in
  `app/schemas/public_content.py` with
  `default_social_image_url: NonEmptyStr | None = None`. Use it for
  `SiteSettingsPublic.seo_defaults`, `Landing.seo` and `LegalPage.seo`. Keep
  `SEODefaults` in `app/schemas/content.py` unchanged so the URL is never
  accepted on an admin write.
- In `app/services/public_content.py`, `_load_seo_defaults` already loads the
  public media ref through `_load_public_media`. Set
  `default_social_image_url` from that `MediaRef.url` (which uses the existing
  `public_media_url`) and keep `default_social_image_media_id`. If the media is
  missing, private or deleted, both fields stay null.
- If `SUPABASE_URL` is unset, `public_media_url` returns a relative path. Leave
  the URL null in that case instead of emitting a relative Open Graph URL.

### Tests

Extend `tests/test_public_content.py`:

- A public social image returns the exact expected absolute URL.
- No image returns null for both fields.
- Private or deleted media returns null for both fields.
- `SUPABASE_URL` unset returns null for the URL.

Update the contract test and the OpenAPI validator.

### Docs

- `docs/api.md`: the public SEO examples include `default_social_image_url`.
- `docs/openapi.yaml`: the new nullable string field on the public SEO objects.
- `docs/backend.md` and `docs/design.md`: the SEO note says the public read
  returns the absolute URL for Open Graph.

### Acceptance

The new tests pass; the public response contains a working absolute URL when
the image is public; the admin response is unchanged; the contract test passes.

## PR shape

- Branch `prabesh-followups` from `prabesh-backend` at `1f9010a`; rebase onto
  `main` after the backend PR merges.
- Commits, in order: this documentation; PR-REV-001.1; PR-REV-001.2;
  PR-REV-001.4. PR-REV-001.3 is a human step recorded here.
- About 445 tests after the changes (428 plus roughly 17).
- `uv run pytest -q`, `uv run alembic check`, `uv run ruff check .`,
  `uv run mypy app`, and the OpenAPI validator and contract test.
- Backend-only paths; no frontend or BFF code. The production BFF change is
  frontend work, documented in the handoff.
- No push until the owner says so.
