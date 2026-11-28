# ADR 0006: Self-hosted FastAPI first

Status: accepted, 28 November 2026.

Phase 1 will run FastAPI on a team-managed UK/London host and use a team-managed Supabase project in London for Postgres and Storage. The backend stays host-agnostic: a container or `uvicorn` process behind a TLS reverse proxy, with Next.js proxying `/api/v1` and `API_ORIGIN` set per environment. This avoids an externally managed hosting dependency for the first deploy; the production host can change later without application code.

ADR 0007 supersedes the cookie-transport detail: the BFF owns its HttpOnly session cookie, Supabase tokens stay server-side, and the BFF calls FastAPI with a Bearer access token. FastAPI still sits behind the same path-preserving proxy, but no longer sets or receives cookies.
