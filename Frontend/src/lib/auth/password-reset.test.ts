import { describe, expect, it } from "vitest";

import { handleAuthConfirm, safeNextPath } from "./confirm";
import { hashEmail } from "./email-hash";
import { requestPasswordReset, updatePassword } from "./password-reset";
import {
  createAuthTestDeps,
  createFakeSupabase,
  defaultBackend,
  TEST_USER,
} from "@/test/auth";

describe("password reset request", () => {
  it("uses the exact /auth/confirm?next=/admin/reset-password redirect", async () => {
    const supabase = createFakeSupabase();
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await requestPasswordReset(deps, {
      email: " admin@example.org ",
    });

    expect(result).toEqual({ ok: true });
    expect(supabase.resetPasswordForEmail).toHaveBeenCalledWith(
      "admin@example.org",
      {
        redirectTo:
          "http://localhost:3000/auth/confirm?next=%2Fadmin%2Freset-password",
      },
    );
  });

  it("does not reveal whether the address exists", async () => {
    const supabase = createFakeSupabase();
    supabase.resetPasswordForEmail.mockResolvedValue({
      data: {},
      error: { message: "User not found", status: 400 },
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    expect(
      await requestPasswordReset(deps, { email: "unknown@example.org" }),
    ).toEqual({ ok: true });
  });
});

describe("password update", () => {
  it("updates the password, audits auth.password_reset and requires TOTP", async () => {
    const supabase = createFakeSupabase();
    const { deps, backend } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await updatePassword(deps, {
      password: "new long password",
      confirmPassword: "new long password",
    });

    expect(result).toEqual({ ok: true, next: "/admin/mfa" });
    expect(supabase.updateUser).toHaveBeenCalledWith({
      password: "new long password",
    });

    const audit = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/audit"),
    );
    const body = (await audit?.json()) as Record<string, unknown>;
    expect(body.event).toBe("password_reset");
    expect(body.email_hash).toBe(hashEmail(TEST_USER.email));
    const serialised = JSON.stringify(body);
    expect(serialised).not.toContain(TEST_USER.email);
    expect(serialised).not.toContain("new long password");
  });

  it("rejects a short or mismatched password before calling Supabase", async () => {
    const supabase = createFakeSupabase();
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    expect(
      await updatePassword(deps, {
        password: "short",
        confirmPassword: "short",
      }),
    ).toEqual({ ok: false, reason: "password_too_short" });

    expect(
      await updatePassword(deps, {
        password: "new long password",
        confirmPassword: "different password",
      }),
    ).toEqual({ ok: false, reason: "password_mismatch" });

    expect(supabase.updateUser).not.toHaveBeenCalled();
  });

  it("keeps a rejected Supabase password as a form error", async () => {
    const supabase = createFakeSupabase();
    supabase.updateUser.mockResolvedValue({
      data: { user: null },
      error: { message: "Password is too weak", status: 422 },
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    expect(
      await updatePassword(deps, {
        password: "new long password",
        confirmPassword: "new long password",
      }),
    ).toEqual({ ok: false, reason: "password_rejected" });
  });
});

describe("auth confirmation callback", () => {
  it("exchanges a recovery code and redirects to the reset page", async () => {
    const supabase = createFakeSupabase();
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    const result = await handleAuthConfirm(deps, {
      code: "pkce-code",
      next: "/admin/reset-password",
    });

    expect(supabase.exchangeCodeForSession).toHaveBeenCalledWith("pkce-code");
    expect(result).toEqual({ redirect: "/admin/reset-password" });
  });

  it("verifies a token_hash email link", async () => {
    const supabase = createFakeSupabase();
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    await handleAuthConfirm(deps, {
      tokenHash: "hash",
      type: "recovery",
      next: "/admin/reset-password",
    });

    expect(supabase.verifyOtp).toHaveBeenCalledWith({
      token_hash: "hash",
      type: "recovery",
    });
  });

  it("redirects to sign-in on a failed exchange or missing code", async () => {
    const supabase = createFakeSupabase();
    supabase.exchangeCodeForSession.mockResolvedValue({
      data: { session: null, user: null },
      error: { message: "Invalid code", status: 400 },
    });
    const { deps } = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
    });

    expect(
      await handleAuthConfirm(deps, {
        code: "bad",
        next: "/admin/reset-password",
      }),
    ).toEqual({ redirect: "/admin/login?error=confirm" });
    expect(await handleAuthConfirm(deps, {})).toEqual({
      redirect: "/admin/login?error=confirm",
    });
  });

  it("rejects open redirects and non-admin next paths", () => {
    expect(safeNextPath("/admin/reset-password")).toBe(
      "/admin/reset-password",
    );
    expect(safeNextPath("/admin")).toBe("/admin");
    expect(safeNextPath("https://evil.example")).toBeNull();
    expect(safeNextPath("//evil.example")).toBeNull();
    expect(safeNextPath("/status")).toBeNull();
    expect(safeNextPath("/admin\\..\\evil")).toBeNull();
  });
});
