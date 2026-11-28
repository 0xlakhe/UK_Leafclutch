import { describe, expect, it } from "vitest";

import { readAdminSession, writeAdminSession } from "./admin-session";
import { hashEmail } from "./email-hash";
import {
  finishAdminSession,
  getMfaState,
  startTotpEnrolment,
  verifyTotp,
} from "./mfa";
import { signOutAdmin } from "./sign-out";
import {
  createAuthTestDeps,
  createFakeSupabase,
  defaultBackend,
  TEST_USER,
} from "@/test/auth";
import { jsonResponse } from "@/test/http";

const NOW = new Date("2026-11-28T09:00:00.000Z");
const NOW_SECONDS = Math.floor(NOW.getTime() / 1_000);

function factor(
  overrides: Partial<{
    id: string;
    factor_type: string;
    status: string;
    friendly_name: string;
  }> = {},
) {
  return {
    id: "factor-id",
    factor_type: "totp",
    status: "verified",
    friendly_name: "Leafclutch admin",
    created_at: "2026-01-01T00:00:00.000Z",
    updated_at: "2026-01-01T00:00:00.000Z",
    ...overrides,
  };
}

function aal(currentLevel: "aal1" | "aal2", nextLevel: "aal1" | "aal2") {
  return {
    data: { currentLevel, nextLevel, currentAuthenticationMethods: [] },
    error: null,
  };
}

describe("MFA state", () => {
  it("reports no session when Supabase has no user", async () => {
    const supabase = createFakeSupabase();
    supabase.getUser.mockResolvedValue({ data: { user: null }, error: null });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await getMfaState(deps)).toEqual({ kind: "no_session" });
  });

  it("asks for a challenge when the user has a verified TOTP factor", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      aal("aal1", "aal2"),
    );
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [factor()], totp: [factor()] },
      error: null,
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await getMfaState(deps)).toEqual({
      kind: "challenge",
      factorId: "factor-id",
    });
  });

  it("asks for enrolment when no verified factor exists", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      aal("aal1", "aal1"),
    );
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [], totp: [] },
      error: null,
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await getMfaState(deps)).toEqual({ kind: "enrol" });
  });

  it("offers to finish the session when the user is aal2 without an admin cookie", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      aal("aal2", "aal2"),
    );
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await getMfaState(deps)).toEqual({ kind: "finish" });
  });

  it("sends an aal2 user with a valid admin cookie to the panel", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      aal("aal2", "aal2"),
    );
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });
    writeAdminSession(deps.cookies, deps.sessionSecret, false, {
      v: 1,
      sub: TEST_USER.id,
      aal: "aal2",
      iat: NOW_SECONDS,
      exp: NOW_SECONDS + 3_600,
    });

    expect(await getMfaState(deps)).toEqual({ kind: "aal2" });
  });
});

describe("TOTP enrolment", () => {
  it("removes stale unverified factors, then returns the QR, secret and factor id", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.listFactors.mockResolvedValue({
      data: {
        all: [
          factor({ id: "stale-1", status: "unverified" }),
          factor({ id: "stale-2", status: "unverified" }),
        ],
        totp: [],
      },
      error: null,
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    const result = await startTotpEnrolment(deps);

    expect(result).toEqual({
      ok: true,
      factorId: "factor-id",
      secret: "JBSWY3DPEHPK3PXP",
      qrCode: "data:image/svg+xml;utf-8,<svg></svg>",
      uri: expect.stringContaining("otpauth://totp/"),
    });
    expect(supabase.mfa.unenroll).toHaveBeenCalledWith({
      factorId: "stale-1",
    });
    expect(supabase.mfa.unenroll).toHaveBeenCalledWith({
      factorId: "stale-2",
    });
    expect(supabase.mfa.enroll).toHaveBeenCalledWith({
      factorType: "totp",
      friendlyName: "Leafclutch admin",
    });
  });

  it("refuses to enrol a second factor when one is already verified", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [factor()], totp: [factor()] },
      error: null,
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await startTotpEnrolment(deps)).toEqual({
      ok: false,
      reason: "already_enrolled",
    });
    expect(supabase.mfa.enroll).not.toHaveBeenCalled();
  });
});

describe("TOTP verification", () => {
  it("challenges and verifies the factor, then registers the aal2 session", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [factor()], totp: [factor()] },
      error: null,
    });
    const { deps, backend, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    const result = await verifyTotp(deps, {
      factorId: "factor-id",
      code: "123 456",
    });

    expect(result).toEqual({ ok: true });
    expect(supabase.mfa.challenge).toHaveBeenCalledWith({
      factorId: "factor-id",
    });
    expect(supabase.mfa.verify).toHaveBeenCalledWith({
      factorId: "factor-id",
      challengeId: "challenge-id",
      code: "123456",
    });
    const sessionRequest = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/session"),
    );
    expect(sessionRequest?.headers.get("authorization")).toBe(
      "Bearer mfa-access-token",
    );
    expect(
      readAdminSession(cookies, deps.sessionSecret, false, NOW_SECONDS + 1),
    ).not.toBeNull();
  });

  it("rejects a malformed code without calling Supabase", async () => {
    const supabase = createFakeSupabase();
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(
      await verifyTotp(deps, { factorId: "factor-id", code: "12ab" }),
    ).toEqual({ ok: false, reason: "code_invalid" });
    expect(supabase.mfa.challenge).not.toHaveBeenCalled();
  });

  it("rejects a code Supabase will not verify", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [factor()], totp: [factor()] },
      error: null,
    });
    supabase.mfa.verify.mockResolvedValue({
      data: null,
      error: { message: "Invalid TOTP code", status: 403 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(
      await verifyTotp(deps, { factorId: "factor-id", code: "000000" }),
    ).toEqual({ ok: false, reason: "code_invalid" });
    expect(
      backend.requests.some((request) =>
        request.url.endsWith("/api/v1/auth/session"),
      ),
    ).toBe(false);
  });

  it("fails closed when the factor does not belong to the user", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.listFactors.mockResolvedValue({
      data: { all: [], totp: [] },
      error: null,
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(
      await verifyTotp(deps, { factorId: "unknown", code: "123456" }),
    ).toEqual({ ok: false, reason: "factor_missing" });
    expect(supabase.mfa.challenge).not.toHaveBeenCalled();
  });

  it("finishes an aal2 session that has no admin cookie yet", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      aal("aal2", "aal2"),
    );
    const { deps, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });

    expect(await finishAdminSession(deps)).toEqual({ ok: true });
    expect(cookies.get("lc_admin_session")).toBeDefined();
  });
});

describe("sign-out", () => {
  it("audits auth.sign_out with the email hash and clears both cookie sets", async () => {
    const supabase = createFakeSupabase();
    const { deps, backend, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });
    cookies.set("lc_admin_session", "admin", {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 3_600,
    });
    cookies.set("lc-sb-auth", "session", {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 3_600,
    });

    await signOutAdmin(deps, {
      ip: "203.0.113.4",
      userAgent: "Vitest",
    });

    expect(supabase.signOut).toHaveBeenCalled();
    expect(cookies.get("lc_admin_session")).toBeUndefined();
    expect(cookies.get("lc-sb-auth")).toBeUndefined();

    const audit = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/audit"),
    );
    const body = (await audit?.json()) as Record<string, unknown>;
    expect(body.event).toBe("sign_out");
    expect(body.email_hash).toBe(hashEmail(TEST_USER.email));
    expect(JSON.stringify(body)).not.toContain(TEST_USER.email);
  });

  it("still clears cookies when Supabase sign-out throws", async () => {
    const supabase = createFakeSupabase();
    supabase.signOut.mockRejectedValue(new Error("network down"));
    const { deps, cookies } = createAuthTestDeps({
      supabase,
      respond: () => jsonResponse({ status: "accepted" }, { status: 202 }),
      now: NOW,
    });
    cookies.set("lc_admin_session", "admin", {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 3_600,
    });

    await signOutAdmin(deps, {});
    expect(cookies.get("lc_admin_session")).toBeUndefined();
  });
});
