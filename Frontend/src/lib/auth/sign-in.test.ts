import { describe, expect, it } from "vitest";

import { readAdminSession } from "./admin-session";
import { hashEmail } from "./email-hash";
import { signInWithPassword } from "./sign-in";
import {
  createAuthTestDeps,
  createFakeSupabase,
  defaultBackend,
  sessionResponse,
  TEST_USER,
} from "@/test/auth";
import { jsonResponse } from "@/test/http";

function assurance(currentLevel: "aal1" | "aal2", nextLevel: "aal1" | "aal2") {
  return {
    data: { currentLevel, nextLevel, currentAuthenticationMethods: [] },
    error: null,
  };
}

describe("password sign-in", () => {
  it("registers an aal2 session, sets the admin cookie and goes to /admin", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      assurance("aal2", "aal2"),
    );
    const { deps, backend, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await signInWithPassword(deps, {
      email: " Admin@Example.org ",
      password: "correct horse battery staple",
      ip: "203.0.113.4",
      userAgent: "Vitest",
    });

    expect(result).toEqual({ ok: true, next: "/admin" });
    expect(supabase.signInWithPassword).toHaveBeenCalledWith({
      email: "Admin@Example.org",
      password: "correct horse battery staple",
    });

    const sessionRequest = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/session"),
    );
    expect(sessionRequest?.method).toBe("POST");
    expect(sessionRequest?.headers.get("authorization")).toBe(
      "Bearer supabase-access-token",
    );

    const admin = readAdminSession(
      cookies,
      deps.sessionSecret,
      deps.secureCookies,
      Math.floor(new Date("2026-11-28T09:00:00.000Z").getTime() / 1_000) + 1,
    );
    expect(admin?.sub).toBe(TEST_USER.id);
    expect(cookies.optionsOf("lc_admin_session")?.httpOnly).toBe(true);
    expect(cookies.optionsOf("lc_admin_session")?.sameSite).toBe("lax");
    expect(cookies.optionsOf("lc_admin_session")?.path).toBe("/");
    expect(cookies.optionsOf("lc_admin_session")?.secure).toBe(false);
    expect(cookies.optionsOf("lc_admin_session")?.maxAge).toBe(43_200);
  });

  it("sends an aal1 user with a verified factor to the TOTP challenge", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      assurance("aal1", "aal2"),
    );
    const { deps, backend, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "correct horse battery staple",
    });

    expect(result).toEqual({ ok: true, next: "/admin/mfa" });
    expect(
      backend.requests.some((request) =>
        request.url.endsWith("/api/v1/auth/session"),
      ),
    ).toBe(false);
    expect(cookies.get("lc_admin_session")).toBeUndefined();
  });

  it("sends an aal1 user with no factor to forced enrolment", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      assurance("aal1", "aal1"),
    );
    const { deps, backend, cookies } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "correct horse battery staple",
    });

    expect(result).toEqual({ ok: true, next: "/admin/mfa?mode=enrol" });
    expect(
      backend.requests.some((request) =>
        request.url.endsWith("/api/v1/auth/session"),
      ),
    ).toBe(false);
    expect(cookies.get("lc_admin_session")).toBeUndefined();
  });

  it("audits a failed sign-in with the SHA-256 hash and no raw email", async () => {
    const supabase = createFakeSupabase();
    supabase.signInWithPassword.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Invalid login credentials", status: 400 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await signInWithPassword(deps, {
      email: "Admin@Example.org",
      password: "wrong password",
      ip: "203.0.113.4",
      userAgent: "Vitest",
    });

    expect(result).toEqual({ ok: false, reason: "invalid_credentials" });

    const audit = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/audit"),
    );
    expect(audit).toBeDefined();
    expect(audit?.headers.get("x-bff-secret")).toBe("bff-test-secret");
    expect(audit?.headers.get("authorization")).toBeNull();

    const body = (await audit?.json()) as Record<string, unknown>;
    expect(body.event).toBe("sign_in_failed");
    expect(body.email_hash).toBe(hashEmail("Admin@Example.org"));
    expect(body.email_hash).toMatch(/^[a-f0-9]{64}$/);
    expect(body.ip).toBe("203.0.113.4");
    expect(body.user_agent).toBe("Vitest");
    expect(JSON.stringify(body)).not.toContain("Admin@Example.org");
    expect(JSON.stringify(body)).not.toContain("wrong password");
  });

  it("locks out after five failures, audits the blocked attempt and stops calling Supabase", async () => {
    const supabase = createFakeSupabase();
    supabase.signInWithPassword.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Invalid login credentials", status: 400 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const credentials = {
      email: "admin@example.org",
      password: "wrong password",
      ip: "203.0.113.4",
    };

    for (let attempt = 0; attempt < 5; attempt += 1) {
      expect(await signInWithPassword(deps, credentials)).toEqual({
        ok: false,
        reason: "invalid_credentials",
      });
    }

    const blocked = await signInWithPassword(deps, credentials);

    expect(blocked).toEqual({
      ok: false,
      reason: "throttled",
      retryAfterSeconds: 900,
    });
    expect(supabase.signInWithPassword).toHaveBeenCalledTimes(5);
    expect(
      backend.requests.filter((request) =>
        request.url.endsWith("/api/v1/auth/audit"),
      ),
    ).toHaveLength(6);
  });

  it("ignores invalid IP input for the audit record", async () => {
    const supabase = createFakeSupabase();
    supabase.signInWithPassword.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Invalid login credentials", status: 400 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "wrong",
      ip: "not-an-ip",
    });

    const audit = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/audit"),
    );
    const body = (await audit?.json()) as Record<string, unknown>;
    expect(body.ip).toBeNull();
  });

  it("does not audit or throttle a Supabase outage as bad credentials", async () => {
    const supabase = createFakeSupabase();
    supabase.signInWithPassword.mockResolvedValue({
      data: { user: null, session: null },
      error: { message: "Service unavailable", status: 503 },
    });
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "correct horse battery staple",
      ip: "203.0.113.4",
    });

    expect(result).toEqual({ ok: false, reason: "unavailable" });
    expect(
      backend.requests.some((request) =>
        request.url.endsWith("/api/v1/auth/audit"),
      ),
    ).toBe(false);
  });

  it("does not issue an admin cookie when /auth/session rejects the token", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      assurance("aal2", "aal2"),
    );
    const { deps, cookies } = createAuthTestDeps({
      supabase,
      respond: () =>
        jsonResponse(
          {
            error: {
              code: "invalid_token",
              message: "The access token is invalid or expired.",
              request_id: "req-1",
            },
          },
          { status: 401 },
        ),
    });

    const result = await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "correct horse battery staple",
    });

    expect(result).toEqual({ ok: false, reason: "session_expired" });
    expect(cookies.get("lc_admin_session")).toBeUndefined();
    expect(cookies.get("lc-sb-auth")).toBeUndefined();
  });

  it("keeps a valid session response's profile", async () => {
    const supabase = createFakeSupabase();
    supabase.mfa.getAuthenticatorAssuranceLevel.mockResolvedValue(
      assurance("aal2", "aal2"),
    );
    const { deps } = createAuthTestDeps({
      supabase,
      respond: () => jsonResponse(sessionResponse("aal2")),
    });

    const result = await signInWithPassword(deps, {
      email: "admin@example.org",
      password: "correct horse battery staple",
    });

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.next).toBe("/admin");
    }
  });
});
