import "server-only";

import type { ApiError } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

import {
  clearAdminSession,
  readAdminSession,
  writeAdminSession,
  type AdminSessionPayload,
} from "./admin-session";
import { clearSupabaseCookies } from "./supabase-cookies";
import type { AuthDeps } from "./types";

export type AuthSessionResponse = components["schemas"]["AuthSessionResponse"];

export type SessionFailure =
  | "session_expired"
  | "mfa_required"
  | "forbidden"
  | "conflict"
  | "unavailable";

export type EstablishResult =
  | { ok: true; data: AuthSessionResponse }
  | { ok: false; reason: SessionFailure };

export function sessionFailureReason(error: ApiError): SessionFailure {
  if (error.status === 401) {
    return "session_expired";
  }

  if (error.code === "mfa_required") {
    return "mfa_required";
  }

  if (error.status === 403) {
    return "forbidden";
  }

  if (error.status === 409) {
    return "conflict";
  }

  return "unavailable";
}

/**
 * POST /auth/session registers the sign-in, then the BFF issues its admin
 * cookie only for an aal2 response. FastAPI remains the authority on the
 * 12-hour idle boundary and every later request re-checks it through
 * GET /auth/me.
 */
export async function establishAdminSession(
  deps: AuthDeps,
  accessToken: string,
): Promise<EstablishResult> {
  const result = await deps.api.createSession(accessToken);

  if (!result.ok) {
    const reason = sessionFailureReason(result.error);

    if (reason === "session_expired") {
      clearAuthCookies(deps);
    }

    return { ok: false, reason };
  }

  if (result.data.session.aal !== "aal2") {
    return { ok: false, reason: "mfa_required" };
  }

  const now = deps.now();
  const idleExpiresAt = new Date(result.data.session.idle_expires_at);
  const maxAge = Math.floor(
    (idleExpiresAt.getTime() - now.getTime()) / 1_000,
  );

  if (!Number.isFinite(maxAge) || maxAge <= 0) {
    clearAuthCookies(deps);
    return { ok: false, reason: "session_expired" };
  }

  writeAdminSession(deps.cookies, deps.sessionSecret, deps.secureCookies, {
    v: 1,
    sub: result.data.user.id,
    aal: "aal2",
    iat: Math.floor(now.getTime() / 1_000),
    exp: Math.floor(now.getTime() / 1_000) + maxAge,
  });

  return { ok: true, data: result.data };
}

export function currentAdminSession(
  deps: AuthDeps,
): AdminSessionPayload | null {
  return readAdminSession(
    deps.cookies,
    deps.sessionSecret,
    deps.secureCookies,
    Math.floor(deps.now().getTime() / 1_000),
  );
}

/** Remove the BFF admin cookie and every Supabase session/PKCE cookie. */
export function clearAuthCookies(deps: AuthDeps): void {
  clearAdminSession(deps.cookies, deps.secureCookies);
  clearSupabaseCookies(deps.cookies, { secure: deps.secureCookies });
}
