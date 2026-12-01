# PR review log

This log records PR review feedback only. Each entry has an ID and a date; the
implementation plan for each item lives in
[`implementation-plan.md`](implementation-plan.md).

## PR-REV-001 — 2026-12-01

- **PR:** backend-only branch (`prabesh-backend`)
- **Reviewer:** mentor
- **Status:** open

> In the next PR fix these: the enquiry rate limit uses the IP of the Next.js
> server, so after 3 enquiries every visitor gets blocked, so forward the real
> visitor IP from the BFF with the secret. Add a dev seed script with sample
> content and give Rakesh access to the dev Supabase. Also return the URL for
> the SEO social image, not just the id.

| ID | Item | Status |
| --- | --- | --- |
| PR-REV-001.1 | BFF visitor IP for the enquiry limit | Fixed — debcf5d |
| PR-REV-001.2 | Dev seed with sample content | Planned |
| PR-REV-001.3 | Rakesh access to the dev Supabase | Planned |
| PR-REV-001.4 | SEO social image URL | Fixed — 752caba |
