# Feature packages

The backend is organised by feature, not by technical layer. Each package under `app/features/` owns its HTTP router, request/response schemas, use cases and the focused query, policy or adapter modules those use cases need.

```text
app/
├── core/              # config, errors, security, pagination, time, middleware, validation, shared contracts
├── db/                # session, IDs, shared media_rules, models/
├── adapters/          # external providers shared by features (Supabase Admin)
└── features/
    ├── auth/          # JWT verification, profile, invite acceptance, dependencies
    ├── users/         # staff lifecycle, invites, invite tokens, credentials, summary
    ├── content/       # workflow, records, queries, invariants, publication, revalidation, summary, admin_contract, collections/
    ├── public_site/   # published seam; landing/site/legal projections
    ├── media/         # lifecycle, references, queries, storage, summary
    ├── enquiries/     # submission, admin handling, export, retention, Turnstile, summary
    ├── outbox/        # email templates, enqueue, sender, delivery, link retention
    ├── approvals/     # client approval schemas, policy, lifecycle, summary
    ├── audit/         # append-only audit write, read, retention, summary
    ├── dashboard/     # role-gated composition of feature-owned summaries
    └── health/        # liveness and readiness
```

Rules:

- A feature may import another feature's public module or schema, but not a feature's internal helpers.
- Keep `app/db/models/` shared: the tables have cross-feature foreign keys, and moving them into feature folders creates circular imports. Shared database-facing Media rules live in `app/db/media_rules.py` so content, approvals and public_site do not depend on the Media feature and collection Media references stay acyclic.
- Shared response projections such as `UserSummary` and `Accepted` live in `app/core/contracts.py`; a feature's own DTOs stay in its `schemas.py` (for example approvals own the approval DTOs).
- Put external provider adapters in `app/adapters/`; put a provider that only one feature uses inside that feature (for example `media/storage.py`, `enquiries/turnstile.py`).
- Keep routers thin: parse/validate, resolve dependencies, call a use case, return the response. Put content mutations in `content/workflow.py`, reads in `content/queries.py`, explicit shared record helpers in `content/records.py`, and shared invariants in `content/invariants.py`. Do not import underscore helpers across sibling modules.
- `content/collections/` is the declaration seam for collection-specific payloads, identity/version mapping, category dependencies, Media references, publication gates, guard tables and review metadata; adding a collection adds one adapter, not a new branch in the workflow. `content/admin_contract.py` emits `Backend/docs/content-collections.json` for the Frontend collection model and starter/template shapes; missing Admin metadata fails generation.
- `public_site/published.py` is the published-read seam; page modules are response projections only. Enquiry submission consumes the seam for approved privacy-version and published Service reads.
