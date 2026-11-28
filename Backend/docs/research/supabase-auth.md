# Supabase Auth findings

## Scope and date

Research for replacing the custom FastAPI auth (`Backend/app/models/auth.py`: users, sessions, invites, password resets, recovery codes, login attempts) with Supabase Auth. Checked 28 November 2026 against Supabase documentation, the GoTrue source (`supabase/auth`, `master`) and the `@supabase/ssr` source. No project settings were read; dashboard details come from the docs. Pricing claims are as documented, not verified against a billing account.

## Decision table

| PRD requirement | Supabase capability | Exact setting / default | Source | Verdict |
|---|---|---|---|---|
| Invite links valid 7 days | One global email-link/OTP lifetime shared by invites, recovery and magic links | `mailer_otp_exp` (Auth > Providers > Email); hosted default 3600s (1 hour); GoTrue default 86400s when unset | [users](https://supabase.com/docs/guides/auth/users), [CLI config](https://supabase.com/docs/guides/local-development/cli/config) | Needs app-side enforcement: 7 days is possible but applies to every email link |
| 12-hour inactivity timeout | Native "Inactivity timeout" | `sessions_inactivity_timeout`; default unset; Pro plan and up | [sessions](https://supabase.com/docs/guides/auth/sessions) | Met natively (43200s), enforced at refresh; FastAPI adds a hard `last_seen_at` boundary |
| 7-day absolute session | Native "Time-box user sessions" | `sessions_timebox`; default unset; Pro plan and up | [sessions](https://supabase.com/docs/guides/auth/sessions) | Configured (604800s); effective at refresh plus up to one JWT lifetime, not a hard cut-off |
| HttpOnly-only cookies | Token cookies possible for server-only apps; `@supabase/ssr` is not HttpOnly by default | `httpOnly: false`, `sameSite: "lax"`, 400-day `maxAge` | [server-side](https://supabase.com/docs/guides/auth/server-side/nextjs), [constants.ts](https://github.com/supabase/ssr/blob/main/src/utils/constants.ts) | BFF owns a separate HttpOnly cookie; tokens stay server-side |
| TOTP mandatory for staff | No project toggle; enforce the `aal` claim | `aal1`/`aal2`; TOTP enabled by default | [MFA](https://supabase.com/docs/guides/auth/auth-mfa) | Needs app-side enforcement |
| Recovery codes | Implemented in GoTrue, off by default; MFA guide still says unsupported | `mfa.recovery_codes.*`: 10 codes, 16 chars, AAL2 to generate | [routes](https://github.com/supabase/auth/blob/master/internal/api/api.go), [MFA guide](https://supabase.com/docs/guides/auth/auth-mfa) | Unverified; see §6 |
| Password hashing (ADR 0003 chose Argon2id) | GoTrue uses bcrypt; algorithm not configurable | `bcrypt` | [admin.go](https://github.com/supabase/auth/blob/master/internal/api/admin.go) | Not a PRD deviation: bcrypt is compliant; PRD SE-2 only requires Supabase Auth to hash passwords |
| 12-character passwords | Native password policy | `password_min_length`, default 6 | [Management API](https://supabase.com/docs/reference/api/v1-update-auth-service-config) | Met (set 12) |
| Failed sign-in audit | Successful logins audited; failed passwords are not | Audit action `login`; no failure action | [audit logs](https://supabase.com/docs/guides/auth/audit-logs), [token.go](https://github.com/supabase/auth/blob/master/internal/api/token.go) | Needs app-side enforcement: BFF writes `POST /auth/audit` with a SHA-256 email hash |
| Admin sign-out of all sessions | No admin endpoint | `/logout?scope=global` needs the user's JWT | [logout.go](https://github.com/supabase/auth/blob/master/internal/api/logout.go) | Needs app-side enforcement |
| FastAPI as only DB client | Data API can be switched off; Auth API is separate | "Enable Data API" toggle | [securing your API](https://supabase.com/docs/guides/api/securing-your-api) | Met |
| Profile keyed by `auth.users.id` | Documented profiles pattern | `references auth.users on delete cascade` | [managing user data](https://supabase.com/docs/guides/auth/managing-user-data) | Met; our profile FK uses `ON DELETE RESTRICT` for history |
| Last-Admin protection | None | — | — | Needs app-side/DB trigger |
| Resend for auth mail | Any SMTP provider; Resend listed | `smtp_host`, `smtp_port`, `smtp_user`, `smtp_pass`, `smtp_admin_email` | [custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp) | Met |

## Detailed findings

### 1. Invite links

`inviteUserByEmail` (`POST /auth/v1/invite`) uses the invite template. Expiry is not invite-specific: `sendInvite` stores the token with `config.Mailer.OtpExpAsDuration()`, the same value as recovery, magic-link and confirmation tokens ([mail.go](https://github.com/supabase/auth/blob/master/internal/api/mail.go)). Supabase states invites expire after Email OTP Expiration, "which defaults to 1 hour" ([users](https://supabase.com/docs/guides/auth/users)); GoTrue's fallback when unset is 86400s ([configuration.go](https://github.com/supabase/auth/blob/master/internal/conf/configuration.go)).

Seven days is `mailer_otp_exp = 604800`. No documented maximum caps it: the CLI key is `auth.email.otp_expiry` (default 3600, no maximum) and GoTrue clamps only at roughly 292 years. The Management API field is an integer ([update auth config](https://supabase.com/docs/reference/api/v1-update-auth-service-config)); the dashboard input cap is undocumented. Raising it also makes password-reset and magic-link tokens valid for 7 days. Recommendation: keep one hour and run invites in the app (`public.invites`, 7-day token, Resend, `POST /admin/users` with `email_confirm: true` on acceptance). Re-inviting an unconfirmed user re-sends the flow ([invite.go](https://github.com/supabase/auth/blob/master/internal/api/invite.go)).

### 2. Sessions

- Access token: `auth.jwt_expiry`, default 3600s, maximum 604800s ([CLI config](https://supabase.com/docs/guides/local-development/cli/config)).
- Refresh tokens are single-use and rotate; disabling rotation makes them non-expiring. There is no separate refresh-token TTL ([sessions](https://supabase.com/docs/guides/auth/sessions)).
- Absolute: `sessions_timebox` (Auth > Sessions); inactivity: `sessions_inactivity_timeout`. Both default off, are "only available on Pro Plans and up", and are checked when the session is next refreshed, so real expiry is the setting plus up to one JWT lifetime ([sessions](https://supabase.com/docs/guides/auth/sessions)).

12 hours = 43200, 7 days = 604800. Dashboard: `https://supabase.com/dashboard/project/_/auth/sessions`. The timebox is checked at refresh, so the observed maximum is the setting plus up to one JWT lifetime. FastAPI therefore does not promise a hard 7-day cut-off; it enforces the hard 12-hour idle boundary with `public.users.last_seen_at` and rejects a missing or stale value with `401 session_idle`. Because the JWT is stateless, a disabled profile must also be checked per request. FastAPI does not SELECT `auth.sessions` for the session response; disabling a profile deletes `auth.sessions` rows through the privileged role.

### 3. Failed sign-ins

`token.go` writes `LoginAction` inside the session transaction and returns before it when the password is wrong; the documented action list has `login` and no failure action ([audit logs](https://supabase.com/docs/guides/auth/audit-logs), [token.go](https://github.com/supabase/auth/blob/master/internal/api/token.go)). Three options:

- **Password Verification Attempt hook** — receives `{user_id, valid}` per password attempt and can record or rate-limit failures; Teams and Enterprise only ([hook](https://supabase.com/docs/guides/auth/auth-hooks/password-verification-hook)).
- **Management API logs** — queries the unified log stream with a personal access token (ClickHouse SQL, max 24-hour range, `source` filter) ([reference](https://supabase.com/docs/reference/api/v1-get-project-logs)).
- **App-side** — the BFF sees each 400/429 and records the failure through `POST /auth/audit` with a SHA-256 email hash. There is no `login_attempts` table; recommended, plus the hook if the plan allows.

Successful sign-ins are audited by Supabase and visible to the BFF; FastAPI records the BFF's `POST /auth/session` call as `auth.sign_in`. The publishable key is public, so `/auth/v1/token` can be called directly; Supabase's IP limits and the hook are the only defences there.

### 4. HttpOnly cookies

`@supabase/ssr` uses cookie storage named `sb-<project_ref>-auth-token`, chunked when large, with defaults `path: "/"`, `sameSite: "lax"`, `httpOnly: false` and a `maxAge` pinned to 400 days ([server-side](https://supabase.com/docs/guides/auth/server-side/nextjs), [constants.ts](https://github.com/supabase/ssr/blob/main/src/utils/constants.ts)). The cookie lifetime is fixed; session validity is enforced by Supabase, not by the cookie. A browser client cannot read an HttpOnly cookie, so `createBrowserClient` is incompatible with the requirement.

Supabase documents HttpOnly storage for "the traditional server-only web app approach" only ([sessions](https://supabase.com/docs/guides/auth/sessions)). Our supported shape is a Next.js BFF that owns its own HttpOnly session cookie; Supabase tokens stay server-side and the BFF forwards `Authorization: Bearer` to FastAPI. The `@supabase/ssr` `sb-<project_ref>-auth-token` cookie is not HttpOnly by default ([createServerClient.ts](https://github.com/supabase/ssr/blob/main/src/createServerClient.ts)), so the application does not rely on that default. No browser client is shipped.

### 5. JWT verification

Two systems: legacy shared secret (not recommended) and signing keys, asymmetric by default for new projects, ES256 recommended ([signing keys](https://supabase.com/docs/guides/auth/signing-keys)).

- JWKS: `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`
- Issuer: `https://<ref>.supabase.co/auth/v1`
- Audience: `authenticated`
- Claims: `sub`, `role`, `aud`, `iss`, `exp`, `iat`, `aal`, `session_id`, `email`, `phone`, `is_anonymous`, plus `amr`, `app_metadata`, `user_metadata` ([JWT claims](https://supabase.com/docs/guides/auth/jwt-fields)).

JWKS verification is the documented path for third-party backends ([jwts](https://supabase.com/docs/guides/auth/jwts)). The endpoint is edge-cached for 10 minutes and clients may cache ~10 more; do not cache longer, and allow 20 minutes around key creation and rotation ([signing keys](https://supabase.com/docs/guides/auth/signing-keys)). FastAPI verifies signature, `iss`, `aud`, `exp`, then loads the profile by `sub`.

### 6. MFA

TOTP enrolment is `POST /auth/v1/factors` (QR/secret), then `POST /factors/{id}/challenge` and `/verify`; `GET /factors` lists them ([TOTP](https://supabase.com/docs/guides/auth/auth-mfa/totp), [routes](https://github.com/supabase/auth/blob/master/internal/api/api.go)). Recovery codes exist at `/factors/recovery-codes` (status, generate, verify, regenerate, delete); generation needs an AAL2 session and at least one other verified factor, and the feature is disabled by default ([openapi.yaml](https://github.com/supabase/auth/blob/master/openapi.yaml), [configuration.go](https://github.com/supabase/auth/blob/master/internal/conf/configuration.go)). The MFA guide still says recovery codes are unsupported, contradicting the API reference; the dashboard toggle is not documented.

`aal` becomes `aal2` after verification and is in the JWT; `amr` records methods ([MFA](https://supabase.com/docs/guides/auth/auth-mfa)). Mandatory MFA is app-side: the BFF issues its session only at `aal2` (forcing enrolment when no factor exists), and FastAPI rejects admin requests without `aal2`. Admin factor inspection: `GET /admin/users/{id}/factors`, `DELETE`/`PUT /admin/users/{id}/factors/{factor_id}` ([api.go](https://github.com/supabase/auth/blob/master/internal/api/api.go)).

### 7. Admin API

All require the secret key (`sb_secret_...`) and sit behind `requireAdminCredentials` ([api.go](https://github.com/supabase/auth/blob/master/internal/api/api.go)).

| Action | Endpoint |
|---|---|
| Invite / re-send | `POST /invite` (again for an unconfirmed user) |
| Create user with password | `POST /admin/users` |
| List / read / update / delete | `GET` `POST` `/admin/users`; `GET` `PUT` `DELETE` `/admin/users/{id}` |
| Disable | `PUT /admin/users/{id}` with `ban_duration` (blocks sign-in only) |
| Reset link / send reset | `POST /admin/generate_link` (`type: recovery`); `POST /recover` |
| Factors | `GET /admin/users/{id}/factors`, `DELETE /admin/users/{id}/factors/{factor_id}` |
| Audit entries | `GET /admin/audit` |

`ban_duration` does not revoke sessions ([managing user data](https://supabase.com/docs/guides/auth/managing-user-data)); deleting the user cascades sessions, and under the documented profile pattern would also delete a cascade-linked profile. We use `ON DELETE RESTRICT` to protect history, so the profile blocks that delete. No admin "sign out all sessions" call exists; `POST /logout?scope=global` authenticates as the user ([logout.go](https://github.com/supabase/auth/blob/master/internal/api/logout.go)). FastAPI can delete `auth.sessions` rows directly, or accept the JWT-expiry window. No per-endpoint admin rate limit is documented; the documented limits cover sign-in, verification and email sending ([rate limits](https://supabase.com/docs/guides/auth/rate-limits)).

### 8. Auth email and SMTP

Custom SMTP is supported and Resend is listed ([custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp)). Site URL and redirect allow-list live under Auth > URL Configuration; an unlisted `redirectTo` falls back to Site URL ([redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)). Templates use `{{ .ConfirmationURL }}`, `{{ .TokenHash }}`, `{{ .SiteURL }}` and `{{ .RedirectTo }}` ([templates](https://supabase.com/docs/guides/auth/auth-email-templates)).

Sharing the outbox's sending subdomain works if SPF/DKIM/DMARC are verified in Resend. Supabase recommends a dedicated auth subdomain separated from marketing — transactional enquiry mail is not marketing — so `auth.example.com` for both is defensible; use distinct local parts and keep suppression separate. The sender is project-wide, so invite and reset share it.

### 9. Auth API versus Data API

Disabling the Data API is supported and recommended when no Supabase client library is used: Integrations > Data API > "Enable Data API" off; "none of the auto-generated REST endpoints respond" ([securing your API](https://supabase.com/docs/guides/api/securing-your-api)). Auth and Storage are separate and keep working. The `auth` schema is not exposed through that API ([managing user data](https://supabase.com/docs/guides/auth/managing-user-data)), so RLS does not affect GoTrue. Keep RLS enabled and deny-by-default on `public` as defence in depth.

### 10. Staff profile

Documented pattern: `public.profiles` with `id uuid primary key references auth.users on delete cascade`, a `security definer` insert trigger, and RLS with no policies by default. Reference only primary keys of Supabase-managed tables ([managing user data](https://supabase.com/docs/guides/auth/managing-user-data)).

For us: `public.users` keyed by `auth.users.id`, with role and `disabled_at`. Email is synced by `POST /auth/session` from the verified JWT, not a Supabase trigger. The profile FK uses `ON DELETE RESTRICT` for our history, not cascade: deleting an auth user fails while the profile or any content actor reference exists, so disable instead of delete. Keep role in the profile or `app_metadata`, never `user_metadata`, which users can edit. Last-Admin stays a trigger plus service check.

## Recommended integration

1. **Next.js BFF** owns sign-in, invite acceptance, reset, TOTP and its own HttpOnly session cookie; Supabase tokens stay server-side, the BFF forwards the access token as Bearer, and the browser never receives the anon key or a Supabase client.
2. **FastAPI** verifies the Bearer JWT against JWKS (ES256, `iss`, `aud=authenticated`), requires `aal2` for admin routes, then loads `public.users` by `sub` and rejects missing or disabled rows. The service-role key stays server-side.
3. **Invites** stay in `public.invites` with the 7-day rule and are sent by Resend; create the confirmed Supabase user at acceptance and keep `mailer_otp_exp` at one hour.
4. **Sessions**: configure `sessions_timebox=604800`, `sessions_inactivity_timeout=43200`, `jwt_expiry=3600`, Pro plan. The timebox is effective at refresh plus up to one JWT lifetime; FastAPI enforces the hard 12-hour idle boundary with `users.last_seen_at`.
5. **Audit and profile**: the BFF records failed sign-ins, sign-outs and self-service resets through `POST /auth/audit` with a SHA-256 email hash; there is no `login_attempts` table. `POST /auth/session` syncs `public.users.email` from the verified JWT. The profile FK uses `ON DELETE RESTRICT`, not cascade; last-Admin remains a trigger plus service check. Resend SMTP uses a dedicated auth subdomain and exact redirect URLs.

## PRD deviations and decisions

- **Password hashing is not a deviation.** Argon2id was ADR 0003's custom-auth design, not a PRD requirement. PRD SE-2 only requires Supabase Auth to hash passwords, and Supabase's bcrypt is compliant.
- **7-day invites** are app-managed in `public.invites`; Supabase's global email-link lifetime stays at one hour.
- **12-hour inactivity** is Pro-plan and enforced at refresh. FastAPI also enforces a hard 12-hour idle boundary with `users.last_seen_at`; the configured 7-day timebox is effective at refresh plus up to one JWT lifetime.
- **Mandatory TOTP and last-Admin** remain application logic.
- **Recovery codes** are implemented but undocumented and off by default; they are not promised in Phase 1.

## Open questions

- Documented maximum for Email OTP Expiration in the dashboard (the API accepts any integer; GoTrue clamps at ~292 years).
- Whether disabling public sign-ups affects admin invites and `POST /admin/users`.
- Audit-log retention, and whether `auth.audit_log_entries` storage counts against the plan.
- Whether the plan includes the unified log query and its retention.
- `sessions.allow_low_aal` exists in GoTrue but is undocumented; its role in a grace period for MFA enrolment is unclear.
