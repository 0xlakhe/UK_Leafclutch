# ADR 0012: Complete the feature seams and generate the Admin collection model

Status: accepted, 18 December 2026. Amends path details in ADR 0011.

## Context

ADR 0011 deepened the major seams, and the follow-up review found five places
where ownership was still incomplete: Enquiry submission hand-wrote published
queries beside the published-read seam; Media references were declared across
collection rules, the Media reference map, database triggers and public
hydration; content mutation choreography was split across sibling modules that
imported private helpers; published reads restated collection payload facts;
and the Frontend harness kept its own collection capability, label, key and
starter-payload copy beside the backend declarations.

## Decision

1. **Enquiry uses the published-read seam.** `public_site.published` owns the
   approved privacy-notice version and published Service-title reads consumed
   by enquiry submission, sharing the Legal-page approval predicate with public
   Legal reads.
2. **One collection-owned Media reference declaration.** Each collection
   declares its Media references once: payload path, stored-payload path or
   version/column facts, guard table, reference query and whether live-public
   Media is enforced at draft time. Draft validation, Media deletion/repair,
   public hydration and a guard-table parity test consume that declaration.
   Existing validation scope is preserved explicitly; shared Media rules live
   in neutral `app/db/media_rules.py` so the declaration seam stays acyclic.
3. **One content mutation workflow.** `content/workflow.py` owns complete
   content mutations behind one interface; `content/queries.py` remains the
   read interface and uses explicit shared helpers in `content/records.py`.
   No sibling module imports underscore helpers.
4. **Published policy uses collection declarations.** The shared published-read
   policy keeps published-version joins, Approval record and Legal-page gates,
   live public Media resolution and omission. Collection declarations own
   payload identity and Media-field facts; `landing.py`, `site.py` and
   `legal.py` remain thin response projections.
5. **Generated Admin collection descriptor.** Backend declarations and the
   backend-owned Admin metadata generate `docs/content-collections.json`.
   Frontend derives its collection model, labels, dashboard groups, create
   templates and starter payloads from that descriptor. A backend contract test
   and `pnpm api:check` fail on drift. No runtime endpoint or OpenAPI endpoint
   shape is added, and local validation stays limited to JSON
   syntax/discriminator and upload preflight.

## Consequences

- A collection fact, Media reference or starter shape changes once in the
  backend and propagates through the generated descriptor.
- Adding a collection requires declaring its Media references and Admin
  metadata; missing metadata fails descriptor generation.
- Database triggers remain the last line; the guard-table parity test covers
  the migration's declared trigger tables.
- Public reads keep the same payload shapes, ETag/304 and cache headers.
- The Frontend harness has a generated `collection-model.generated.ts`;
  production Admin work should reuse the same descriptor if it consumes this
  contract.

## Alternatives considered

- **Keep hand-written Frontend tables:** avoids a generator but continues
  invisible drift in capability flags, labels, keys and starter shapes.
- **Expose collection metadata as a runtime Admin endpoint:** adds an
  authenticated API surface and runtime coupling for build-time facts.
- **Let Media import content adapters while content imports Media policy:**
  creates a feature cycle; neutral `app/db/media_rules.py` avoids it.

## References

- `Backend/app/features/public_site/published.py`,
  `Backend/app/features/enquiries/submit.py`
- `Backend/app/features/content/collections/base.py`,
  `Backend/app/features/media/references.py`,
  `Backend/app/db/media_rules.py`
- `Backend/app/features/content/{workflow.py,queries.py,records.py}`
- `Backend/app/features/content/admin_contract.py`,
  `Backend/docs/content-collections.json`
- `Frontend/scripts/collection-model-format.mjs`,
  `Frontend/src/lib/admin/collection-model.generated.ts`
- ADR 0008 (Media storage consistency), ADR 0011 (deep module seams)
