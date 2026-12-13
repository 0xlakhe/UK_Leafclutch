# ADR 0010: BFF client-IP trust for the enquiry limiter

Status: accepted, 1 December 2026.

## Context

The public enquiry route limits each visitor to 3 submissions per 10 minutes. Before this decision the route read Cloudflare's `CF-Connecting-IP` when present and otherwise used the socket peer. In production the browser calls the Next.js BFF, not FastAPI: the BFF is the direct client, so the socket peer is the BFF and every visitor shared one bucket. A single visitor could therefore exhaust the whole site's allowance. The unauthenticated header was also only as trustworthy as the origin firewall.

The BFF already shares `BFF_SHARED_SECRET` with FastAPI for `POST /auth/audit`; the same server-to-server channel can carry a validated visitor address.

## Decision

- The BFF is the only caller of `POST /api/v1/public/enquiries`. It sends `X-BFF-Secret` and the visitor's address in `X-Client-IP`.
- At its own edge the BFF reads `CF-Connecting-IP`, validates the value, discards any browser-supplied `X-Client-IP` and overwrites the header. The browser never chooses the limiter key.
- FastAPI's `require_client_ip` dependency depends on `require_bff_secret` and validates `X-Client-IP` with `ipaddress.ip_address`. It accepts IPv4 and IPv6, rejects non-IP values and values over 64 characters, and returns the canonical `str(ip)` so equivalent IPv6 spellings share one bucket.
- Failure is closed: `BFF_SHARED_SECRET` unset returns `503 dependency_unavailable`; a missing or wrong secret returns `401 unauthorized`; a missing or invalid `X-Client-IP` returns `400 invalid_client_ip`.
- FastAPI never reads `CF-Connecting-IP` for this route, never uses the socket peer as the visitor identity and never trusts a header from the browser.
- The address is limiter-only. It is not stored on the enquiry, logged, audited or placed in an email. The per-email bucket still hashes the address before use.

The limiter itself remains the in-process fixed window from D-RATE-LIMIT: one API worker, counters per process, cleared on restart and not shared. This decision changes the key, not the storage. A second worker or a durable limiter would need a contract change.

## Consequences

- Different visitors behind the same BFF get separate buckets, and one visitor keeps one bucket across BFF instances and socket peers.
- A caller that does not hold the BFF secret cannot submit an enquiry or rotate the limiter key, even if it can reach the origin.
- The BFF is now part of the limiter's trust chain: if its edge value is wrong, the limits are wrong. Deployment must keep the BFF behind Cloudflare (or an equivalent trusted proxy), strip inbound `X-Client-IP`, and firewall the API origin to the BFF and Cloudflare. The BFF handoff is in `docs/deployment.md` §4.4.3 and the launch checklist in §10.7.
- A lost or leaked `BFF_SHARED_SECRET` allows unlimited enquiry submissions until rotation. It is already a server-only secret; rotate it in the backend and BFF together.
- Local tests can still present the headers directly because they exercise FastAPI without the BFF; the test client supplies the shared secret and a fixed `127.0.0.1`.

## Alternatives considered

- **Trust `CF-Connecting-IP` at FastAPI:** works only when Cloudflare reaches FastAPI directly. Behind the BFF the header describes the BFF's client, not the visitor, and an origin-reachable caller can forge it.
- **Use the socket peer:** correct only when the BFF forwards the original connection, which it does not. It collapses every visitor into one bucket.
- **Rate-limit at the BFF only:** moves state into the BFF, duplicates the documented FastAPI contract and loses the backstop inside the single API worker.
- **A signed IP header:** stronger against a compromised BFF network path, but adds key management and a canonicalisation format for no gain over the existing constant-time shared secret on a server-to-server call.

## References

- `Backend/app/features/auth/dependencies.py` — `require_client_ip`.
- `Backend/app/features/enquiries/router_public.py`.
- `Backend/docs/api.md` §4.4.
- `Backend/docs/deployment.md` §4.4.3 and §10.7.
- `Backend/docs/design.md` §10 (D-RATE-LIMIT).
