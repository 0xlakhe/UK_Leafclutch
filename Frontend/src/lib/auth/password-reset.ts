import "server-only";

import { auditAuthFailureOrEvent } from "./audit";
import { clearAuthCookies } from "./session";
import type { AuthDeps } from "./types";

export type PasswordFailure =
  | "password_too_short"
  | "password_too_long"
  | "password_mismatch"
  | "password_rejected"
  | "session_expired"
  | "rate_limited"
  | "unavailable";

export type RequestResetResult =
  | { ok: true }
  | { ok: false; reason: "rate_limited" | "unavailable" };

export type UpdatePasswordResult =
  | { ok: true; next: "/admin/mfa" }
  | { ok: false; reason: PasswordFailure };

const MIN_PASSWORD_LENGTH = 12;
const MAX_PASSWORD_LENGTH = 128;

/** A missing or revoked recovery session: clear the stale cookies and expire. */
function expireSession(deps: AuthDeps): UpdatePasswordResult {
  clearAuthCookies(deps);
  return { ok: false, reason: "session_expired" };
}

function isMissingSession(error: { name?: string; code?: string }): boolean {
  return (
    error.name === "AuthSessionMissingError" ||
    error.code === "session_not_found" ||
    error.code === "session_missing"
  );
}

/**
 * Send a Supabase recovery email. The redirect is exactly
 * /auth/confirm?next=/admin/reset-password so the BFF exchanges the code
 * server-side before showing the password form.
 *
 * The response deliberately does not reveal whether an account exists.
 */
export async function requestPasswordReset(
  deps: AuthDeps,
  input: { email: string },
): Promise<RequestResetResult> {
  const redirectTo = `${deps.appUrl}/auth/confirm?next=${encodeURIComponent(
    "/admin/reset-password",
  )}`;

  try {
    const { error } = await deps.supabase.auth.resetPasswordForEmail(
      input.email.trim(),
      { redirectTo },
    );

    if (error && "status" in error) {
      if (error.status === 429) {
        return { ok: false, reason: "rate_limited" };
      }

      if (error.status === undefined || error.status >= 500) {
        return { ok: false, reason: "unavailable" };
      }
    }

    return { ok: true };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/**
 * Update the password for the recovery session, audit auth.password_reset
 * with a SHA-256 email hash, and require TOTP before an admin session exists.
 */
export async function updatePassword(
  deps: AuthDeps,
  input: { password: string; confirmPassword: string },
): Promise<UpdatePasswordResult> {
  if (input.password.length < MIN_PASSWORD_LENGTH) {
    return { ok: false, reason: "password_too_short" };
  }

  if (input.password.length > MAX_PASSWORD_LENGTH) {
    return { ok: false, reason: "password_too_long" };
  }

  if (input.password !== input.confirmPassword) {
    return { ok: false, reason: "password_mismatch" };
  }

  try {
    const user = await deps.supabase.auth.getUser();

    if (user.error) {
      if (user.error.status === 400 && isMissingSession(user.error)) {
        return expireSession(deps);
      }

      return user.error.status === 401 || user.error.status === 403
        ? expireSession(deps)
        : { ok: false, reason: "unavailable" };
    }

    if (!user.data.user) {
      return expireSession(deps);
    }

    const updated = await deps.supabase.auth.updateUser({
      password: input.password,
    });

    if (updated.error) {
      return { ok: false, reason: "password_rejected" };
    }

    await auditAuthFailureOrEvent(deps, {
      event: "password_reset",
      email: updated.data.user?.email ?? user.data.user.email,
      userId: updated.data.user?.id ?? user.data.user.id,
    });

    return { ok: true, next: "/admin/mfa" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
