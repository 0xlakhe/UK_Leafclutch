import "server-only";

import { auditAuthFailureOrEvent } from "./audit";
import { hashEmail } from "./email-hash";
import {
  currentAdminSession,
  establishAdminSession,
  type SessionFailure,
} from "./session";
import type { AuthDeps } from "./types";

export type SignInSuccessTarget =
  | "/admin"
  | "/admin/mfa"
  | "/admin/mfa?mode=enrol";

export type SignInResult =
  | { ok: true; next: SignInSuccessTarget }
  | {
      ok: false;
      reason: "invalid_credentials" | "throttled" | SessionFailure;
      retryAfterSeconds?: number;
    };

export type SignInInput = {
  email: string;
  password: string;
  ip?: string | null;
  userAgent?: string | null;
};

export function loginThrottleKey(email: string, ip: string | null): string {
  return `${hashEmail(email)}|${ip ?? "unknown"}`;
}

/**
 * Password sign-in. An aal2 result registers the admin session; an aal1
 * result is kept for the TOTP challenge/enrolment page and never receives the
 * admin cookie. Every failure is audited with a SHA-256 email hash.
 *
 * Phase 1 throttle state is per Next.js instance; Supabase Auth's own limits
 * remain the backstop.
 */
export async function signInWithPassword(
  deps: AuthDeps,
  input: SignInInput,
): Promise<SignInResult> {
  const email = input.email.trim();
  const key = loginThrottleKey(email, input.ip ?? null);
  const now = deps.now().getTime();
  const gate = deps.throttle.check(key, now);

  if (!gate.allowed) {
    await auditAuthFailureOrEvent(deps, {
      event: "sign_in_failed",
      email,
      ip: input.ip,
      userAgent: input.userAgent,
    });

    return {
      ok: false,
      reason: "throttled",
      retryAfterSeconds: gate.retryAfterSeconds,
    };
  }

  try {
    const { data, error } = await deps.supabase.auth.signInWithPassword({
      email,
      password: input.password,
    });

    if (error) {
      if (error.status === undefined || error.status >= 500) {
        return { ok: false, reason: "unavailable" };
      }

      if (error.status === 429) {
        return {
          ok: false,
          reason: "throttled",
          retryAfterSeconds: 900,
        };
      }
    }

    if (error || !data.session || !data.user) {
      deps.throttle.recordFailure(key, now);
      await auditAuthFailureOrEvent(deps, {
        event: "sign_in_failed",
        email,
        ip: input.ip,
        userAgent: input.userAgent,
      });

      return { ok: false, reason: "invalid_credentials" };
    }

    deps.throttle.recordSuccess(key);

    const assurance =
      await deps.supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    const currentLevel = assurance.data?.currentLevel ?? null;
    const nextLevel = assurance.data?.nextLevel ?? null;

    if (currentLevel === "aal2") {
      const established = await establishAdminSession(
        deps,
        data.session.access_token,
      );

      if (!established.ok) {
        return { ok: false, reason: established.reason };
      }

      return { ok: true, next: "/admin" };
    }

    return {
      ok: true,
      next: nextLevel === "aal2" ? "/admin/mfa" : "/admin/mfa?mode=enrol",
    };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** True when this request already carries a valid, unexpired admin cookie. */
export function hasAdminSession(deps: AuthDeps): boolean {
  return currentAdminSession(deps) !== null;
}
