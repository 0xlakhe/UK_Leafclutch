# ADR 0011: Deep feature seams and one Admin action shell

Status: accepted, 18 December 2026.

## Context

The application already had feature packages, but several rules still had more
than one owner: the Admin dashboard restated collection, Approval record,
invite and audit rules; collection adapters copied category, public Media,
discriminator and publication checks; Media lifecycle steps were sequenced by
callers; public reads repeated published-version, approval, legal and Media
predicates across SQL strings and loaders; and the Next.js admin had two
parallel action cores plus a local mirror of the content payload schema.

The database guards remain the last line, and the Phase 1 HTTP/OpenAPI contract
and PostgreSQL schema do not change under this decision.

## Decision

1. **Feature-owned dashboard summaries.** The dashboard service only gates
   roles and composes the owning feature's summary module: content, approvals,
   media, enquiries, users/invites and audit each own their query, rules and
   response model. The data-only dashboard contract stays unchanged, and
   Editor responses still run no Admin-only summary query.
2. **Declared collection facts over one content workflow.** Collection adapters
   declare payload model, identity/version mapping, category and Media
   references, publication gate, reference guard and review-summary metadata.
   `content/invariants.py` owns discriminator checks, category dependencies,
   live public Media checks, publication gates and reference blockers; a
   missing declaration fails at class definition. Publication-gate predicates
   are shared with public reads through `content/publication.py` and
   `approvals/policy.py`.
3. **One Media lifecycle owner.** `media/lifecycle.py` owns presign, verified
   completion, visibility moves with compensation, soft delete, reconciliation
   and repair. `app/db/media_rules.py` owns live public/private Media predicates,
   live Media preconditions/loading and database-guard error translation;
   `media/references.py` is the single service-side reference map. Content,
   approvals and public reads consume those rules instead of copying them.
4. **One published-read seam.** `public_site/published.py` owns
   published-version joins, the active/unexpired Approval record gate, the
   approved Legal-version gate, live public Media resolution, payload hydration
   and the omit-and-log policy. Landing, Site settings and Legal page modules
   are projections over that seam.
5. **One Admin action shell.** `Frontend/src/lib/admin/action-shell.ts` runs
   same-origin/session preconditions, FormData decoding, typed service calls,
   backend error-envelope mapping, redirects and revalidation. Route action
   files are small input adapters; client-side role checks and mirrored field
   validation are removed. Local checks stay limited to JSON syntax and the
   collection discriminator, values needed to construct a valid request, and
   the browser upload preflight.

## Consequences

- A rule change belongs in the owning feature module or policy; dashboard,
  page loaders and route adapters should not need matching edits.
- Database guards remain the last line; service rules may reject earlier with
  the same documented error responses.
- Public reads keep their existing SQL projection/perf shape through SQLAlchemy
  queries, ETag/304 and cache headers.
- Admin forms rely on FastAPI 422/403/409 responses for field and role errors;
  the UI renders them through the existing issue mapper.
- The dashboard summary and published-read seams, Media lifecycle and content
  invariants add focused contract tests; route actions are tested through the
  shared shell.

## Alternatives considered

- **Leave rules in each adapter/loader/action core:** fewer files initially,
  but future collections, Media transitions and Phase 2 public pages would copy
  the same rules again.
- **Generate a client runtime validator from OpenAPI/Pydantic:** viable later
  for richer client feedback, but unnecessary for Phase 1; FastAPI is already
  authoritative and returns field-addressed 422 errors.
- **Move rules into database triggers:** the database stays the last line, not
  the only owner; application errors need specific status codes and messages.

## References

- `Backend/app/features/content/invariants.py`,
  `Backend/app/features/content/publication.py`
- `Backend/app/features/media/lifecycle.py`,
  `Backend/app/db/media_rules.py`,
  `Backend/app/features/media/references.py`
- `Backend/app/features/public_site/published.py`
- `Backend/docs/design.md` §6 and `Backend/docs/backend.md` §4, §9, §10
- `Frontend/src/lib/admin/action-shell.ts`, `Frontend/README.md`,
  `Frontend/docs/plan.md`
- ADR 0002 (immutable versioning), ADR 0008 (Media storage consistency),
  ADR 0009 (BFF cookie transport)
