import "server-only";

import type { ApiError } from "@/lib/api/errors";

import type { Invite } from "./api";
import { signInWithPassword, type SignInSuccessTarget } from "./sign-in";
import type { AuthDeps } from "./types";

export type InviteView =
  | { kind: "valid"; invite: Invite }
  | { kind: "accepted"; invite: Invite }
  | { kind: "not_found" }
  | { kind: "gone" }
  | { kind: "unavailable" };

export type AcceptFailure =
  | "not_found"
  | "gone"
  | "email_conflict"
  | "invalid"
  | "password_too_short"
  | "password_too_long"
  | "password_mismatch"
  | "unavailable"
  | "invalid_credentials"
  | "throttled"
  | "session_expired"
  | "mfa_required"
  | "forbidden"
  | "conflict";

export type AcceptResult =
  | { ok: true; next: SignInSuccessTarget }
  | {
      ok: false;
      reason: AcceptFailure;
      accepted?: boolean;
      retryAfterSeconds?: number;
    };

const MIN_PASSWORD_LENGTH = 12;
const MAX_PASSWORD_LENGTH = 128;

/** GET /auth/invites/{token} as a page-safe state. */
export async function loadInvite(
  deps: AuthDeps,
  token: string,
): Promise<InviteView> {
  const result = await deps.api.validateInvite(token);

  if (!result.ok) {
    if (result.status === 404) {
      return { kind: "not_found" };
    }

    if (result.status === 410) {
      return { kind: "gone" };
    }

    return { kind: "unavailable" };
  }

  return result.data.accepted_at
    ? { kind: "accepted", invite: result.data }
    : { kind: "valid", invite: result.data };
}

function inviteFailure(error: ApiError): AcceptFailure {
  if (error.status === 404) {
    return "not_found";
  }

  if (error.status === 410) {
    return "gone";
  }

  if (error.code === "email_conflict") {
    return "email_conflict";
  }

  if (error.status === 422) {
    return "invalid";
  }

  if (error.status === 409) {
    return "conflict";
  }

  return "unavailable";
}

/**
 * POST /auth/invites/accept with a validated password, then a Supabase
 * password sign-in. A new staff account has no TOTP factor, so the user is
 * always sent to forced enrolment; the admin cookie waits for aal2.
 */
export async function acceptInviteAndSignIn(
  deps: AuthDeps,
  input: {
    token: string;
    password: string;
    confirmPassword: string;
    ip?: string | null;
    userAgent?: string | null;
  },
): Promise<AcceptResult> {
  if (input.password.length < MIN_PASSWORD_LENGTH) {
    return { ok: false, reason: "password_too_short" };
  }

  if (input.password.length > MAX_PASSWORD_LENGTH) {
    return { ok: false, reason: "password_too_long" };
  }

  if (input.password !== input.confirmPassword) {
    return { ok: false, reason: "password_mismatch" };
  }

  const accepted = await deps.api.acceptInvite({
    token: input.token,
    password: input.password,
  });

  if (!accepted.ok) {
    return { ok: false, reason: inviteFailure(accepted.error) };
  }

  const signedIn = await signInWithPassword(deps, {
    email: accepted.data.user.email,
    password: input.password,
    ip: input.ip,
    userAgent: input.userAgent,
  });

  if (!signedIn.ok) {
    return {
      ok: false,
      reason: signedIn.reason,
      accepted: true,
      retryAfterSeconds: signedIn.retryAfterSeconds,
    };
  }

  return { ok: true, next: "/admin/mfa?mode=enrol" };
}
