# PR-REV-001 implementation plan

Scope: the applicable review items in [`pr-review.md`](pr-review.md).
Rakesh's access to the dev Supabase is an operational request, not a PR
change, so it is out of scope.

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
- Commits, in order: this documentation; PR-REV-001.1; PR-REV-001.4.
- `uv run pytest -q`, `uv run alembic check`, `uv run ruff check .`,
  `uv run mypy app`, and the OpenAPI validator and contract test.
- Backend-only paths; no frontend or BFF code. The production BFF change is
  frontend work, documented in the handoff.
- No push until the owner says so.
