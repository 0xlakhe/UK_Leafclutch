import "server-only";

import {
  currentAdminSession,
  establishAdminSession,
  type SessionFailure,
} from "./session";
import type { AuthDeps } from "./types";

type FactorLike = {
  id: string;
  factor_type: string;
  status: string;
  friendly_name?: string;
};

export type MfaState =
  | { kind: "no_session" }
  | { kind: "aal2" }
  | { kind: "finish" }
  | { kind: "challenge"; factorId: string }
  | { kind: "enrol" }
  | { kind: "error" };

export type EnrolmentResult =
  | {
      ok: true;
      factorId: string;
      secret: string;
      qrCode: string;
      uri: string;
    }
  | {
      ok: false;
      reason: "no_session" | "already_enrolled" | "unavailable";
    };

export type VerifyResult =
  | { ok: true }
  | {
      ok: false;
      reason:
        | "code_invalid"
        | "factor_missing"
        | "no_session"
        | SessionFailure;
    };

function totpFactorList(factors: unknown): FactorLike[] {
  if (!factors || typeof factors !== "object" || !("all" in factors)) {
    return [];
  }

  const all = (factors as { all?: unknown }).all;

  if (!Array.isArray(all)) {
    return [];
  }

  return all.filter(
    (factor): factor is FactorLike =>
      Boolean(factor) &&
      typeof factor === "object" &&
      typeof (factor as FactorLike).id === "string" &&
      (factor as FactorLike).factor_type === "totp",
  );
}

function verifiedTotp(factors: unknown): FactorLike | undefined {
  return totpFactorList(factors).find((factor) => factor.status === "verified");
}

/** Decide what the TOTP page must show for the current Supabase session. */
export async function getMfaState(deps: AuthDeps): Promise<MfaState> {
  try {
    const { data, error } = await deps.supabase.auth.getUser();

    if (error) {
      return error.status === 401 || error.status === 403
        ? { kind: "no_session" }
        : { kind: "error" };
    }

    if (!data.user) {
      return { kind: "no_session" };
    }

    const assurance =
      await deps.supabase.auth.mfa.getAuthenticatorAssuranceLevel();

    if (assurance.error) {
      return { kind: "error" };
    }

    if (assurance.data?.currentLevel === "aal2") {
      return currentAdminSession(deps) ? { kind: "aal2" } : { kind: "finish" };
    }

    const factors = await deps.supabase.auth.mfa.listFactors();

    if (factors.error) {
      return { kind: "error" };
    }

    const verified = verifiedTotp(factors.data);

    return verified
      ? { kind: "challenge", factorId: verified.id }
      : { kind: "enrol" };
  } catch {
    return { kind: "error" };
  }
}

/**
 * Create a TOTP factor. Supabase returns the QR code and secret once; this
 * value is returned to the authenticated aal1 page and never stored.
 * Unverified factors from abandoned attempts are removed first.
 */
export async function startTotpEnrolment(
  deps: AuthDeps,
): Promise<EnrolmentResult> {
  try {
    const user = await deps.supabase.auth.getUser();

    if (user.error) {
      return user.error.status === 401 || user.error.status === 403
        ? { ok: false, reason: "no_session" }
        : { ok: false, reason: "unavailable" };
    }

    if (!user.data.user) {
      return { ok: false, reason: "no_session" };
    }

    const factors = await deps.supabase.auth.mfa.listFactors();

    if (factors.error) {
      return { ok: false, reason: "unavailable" };
    }

    if (verifiedTotp(factors.data)) {
      return { ok: false, reason: "already_enrolled" };
    }

    for (const factor of totpFactorList(factors.data)) {
      try {
        await deps.supabase.auth.mfa.unenroll({ factorId: factor.id });
      } catch {
        // A stale factor that will not unenroll must not block a new attempt.
      }
    }

    const enrolled = await deps.supabase.auth.mfa.enroll({
      factorType: "totp",
      friendlyName: "Leafclutch admin",
    });

    if (enrolled.error || !enrolled.data || enrolled.data.type !== "totp") {
      return { ok: false, reason: "unavailable" };
    }

    const totp = "totp" in enrolled.data ? enrolled.data.totp : undefined;

    if (!totp?.secret || !totp.qr_code) {
      return { ok: false, reason: "unavailable" };
    }

    return {
      ok: true,
      factorId: enrolled.data.id,
      secret: totp.secret,
      qrCode: totp.qr_code,
      uri: totp.uri,
    };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Challenge and verify a TOTP code, then register the aal2 admin session. */
export async function verifyTotp(
  deps: AuthDeps,
  input: { factorId: string; code: string },
): Promise<VerifyResult> {
  const code = input.code.replace(/\D/g, "");

  if (code.length !== 6) {
    return { ok: false, reason: "code_invalid" };
  }

  try {
    const factors = await deps.supabase.auth.mfa.listFactors();

    if (factors.error) {
      return { ok: false, reason: "unavailable" };
    }

    const factor = totpFactorList(factors.data).find(
      (candidate) => candidate.id === input.factorId,
    );

    if (!factor) {
      return { ok: false, reason: "factor_missing" };
    }

    const challenge = await deps.supabase.auth.mfa.challenge({
      factorId: input.factorId,
    });

    if (challenge.error || !challenge.data) {
      return { ok: false, reason: "unavailable" };
    }

    const verified = await deps.supabase.auth.mfa.verify({
      factorId: input.factorId,
      challengeId: challenge.data.id,
      code,
    });

    if (verified.error || !verified.data) {
      return { ok: false, reason: "code_invalid" };
    }

    let token = verified.data.access_token;

    if (!token) {
      const session = await deps.supabase.auth.getSession();
      token = session.data.session?.access_token ?? "";
    }

    if (!token) {
      return { ok: false, reason: "no_session" };
    }

    const established = await establishAdminSession(deps, token);

    return established.ok
      ? { ok: true }
      : { ok: false, reason: established.reason };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/**
 * Recovery path for an aal2 Supabase session whose admin cookie is missing,
 * for example when /auth/session failed after a successful TOTP check.
 */
export async function finishAdminSession(
  deps: AuthDeps,
): Promise<VerifyResult> {
  try {
    const session = await deps.supabase.auth.getSession();

    if (!session.data.session?.access_token) {
      return { ok: false, reason: "no_session" };
    }

    const assurance =
      await deps.supabase.auth.mfa.getAuthenticatorAssuranceLevel();

    if (assurance.data?.currentLevel !== "aal2") {
      return { ok: false, reason: "mfa_required" };
    }

    const established = await establishAdminSession(
      deps,
      session.data.session.access_token,
    );

    return established.ok
      ? { ok: true }
      : { ok: false, reason: established.reason };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
