# Feature packages

The backend is organised by feature, not by technical layer. Each package under `app/features/` owns its HTTP router, request/response schemas, use cases and the focused query, policy or adapter modules those use cases need.

```text
app/
├── core/              # config, errors, security, pagination, time, middleware, validation, shared contracts
├── db/                # session, IDs, public-read SQL, models/
├── adapters/          # external providers shared by features (Supabase Admin)
└── features/
    ├── auth/          # JWT verification, profile, invite acceptance, dependencies
    ├── users/         # staff lifecycle, invites, invite tokens, credentials
    ├── content/       # content lifecycle: drafting, publishing, queries, collections/, revalidation
    ├── public_site/   # published landing, site settings, legal reads
    ├── media/         # uploads, visibility, signed URLs, reconciliation, storage
    ├── enquiries/     # submission, admin handling, export, retention, Turnstile
    ├── outbox/        # email templates, enqueue, sender, delivery, link retention
    ├── approvals/     # client approval schemas, policy and lifecycle
    ├── audit/         # append-only audit write, read and retention
    ├── dashboard/     # admin summary aggregate read
    └── health/        # liveness and readiness
```

Rules:

- A feature may import another feature's public service or schema, but not a feature's internal helpers.
- Keep `app/db/models/` shared: the tables have cross-feature foreign keys, and moving them into feature folders creates circular imports.
- Shared response projections such as `UserSummary` and `Accepted` live in `app/core/contracts.py`; a feature's own DTOs stay in its `schemas.py` (for example approvals own the approval DTOs).
- Put external provider adapters in `app/adapters/`; put a provider that only one feature uses inside that feature (for example `media/storage.py`, `enquiries/turnstile.py`).
- Keep routers thin: parse/validate, resolve dependencies, call a use case, return the response. Put workflow and SQL in the feature's service/query modules.
- `content/collections/` is the seam for collection-specific payloads; adding a collection adds one adapter, not a new branch in the workflow.
