import { describe, expect, it } from "vitest";

import { writeAdminSession } from "./admin-session";
import { expireAdminSession, requireAdminSession } from "./guard";
import {
  createAuthTestDeps,
  createFakeSupabase,
  defaultBackend,
  sessionResponse,
  TEST_USER,
} from "@/test/auth";
import { jsonResponse } from "@/test/http";

const NOW = new Date("2026-11-28T09:00:00.000Z");
const NOW_SECONDS = Math.floor(NOW.getTime() / 1_000);

function depsWithAdminCookie(
  respond: (request: Request) => Response | Promise<Response> = defaultBackend,
  sub = TEST_USER.id,
) {
  const test = createAuthTestDeps({
    supabase: createFakeSupabase(),
    respond,
    now: NOW,
  });
  writeAdminSession(test.cookies, test.deps.sessionSecret, false, {
    v: 1,
    sub,
    aal: "aal2",
    iat: NOW_SECONDS,
    exp: NOW_SECONDS + 43_200,
  });
  return test;
}

describe("admin guard", () => {
  it("redirects to sign-in when the admin cookie is missing", async () => {
    const { deps, backend } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: defaultBackend,
      now: NOW,
    });

    expect(await requireAdminSession(deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/admin/login?reason=expired",
    });
    expect(backend.requests).toHaveLength(0);
  });

  it("redirects when the admin cookie is expired", async () => {
    const { deps } = createAuthTestDeps({
      supabase: createFakeSupabase(),
      respond: defaultBackend,
      now: new Date(NOW.getTime() + 43_201_000),
    });
    writeAdminSession(deps.cookies, deps.sessionSecret, false, {
      v: 1,
      sub: TEST_USER.id,
      aal: "aal2",
      iat: NOW_SECONDS,
      exp: NOW_SECONDS + 43_200,
    });

    expect(await requireAdminSession(deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/admin/login?reason=expired",
    });
  });

  it("loads the profile through GET /auth/me with the Bearer token", async () => {
    const { deps, backend } = depsWithAdminCookie();

    const result = await requireAdminSession(deps);

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.profile.email).toBe(TEST_USER.email);
      expect(result.session.aal).toBe("aal2");
    }

    const me = backend.requests.find((request) =>
      request.url.endsWith("/api/v1/auth/me"),
    );
    expect(me?.headers.get("authorization")).toBe(
      "Bearer supabase-access-token",
    );
  });

  it("routes a 401 session_idle to the clearing route", async () => {
    const { deps } = depsWithAdminCookie(() =>
      jsonResponse(
        {
          error: {
            code: "session_idle",
            message: "Your session expired after 12 hours of inactivity.",
            request_id: "req-idle",
          },
        },
        { status: 401 },
      ),
    );

    expect(await requireAdminSession(deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=idle",
    });
  });

  it("routes a 401 invalid_token to the clearing route", async () => {
    const { deps } = depsWithAdminCookie(() =>
      jsonResponse(
        {
          error: {
            code: "invalid_token",
            message: "The access token is invalid or expired.",
          },
        },
        { status: 401 },
      ),
    );

    expect(await requireAdminSession(deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    });
  });

  it("clears both cookie sets when the session is expired", async () => {
    const { deps, cookies } = depsWithAdminCookie();
    cookies.set("lc-sb-auth", "session", {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 3_600,
    });

    expect(await expireAdminSession(deps, "idle")).toBe(
      "/admin/login?reason=idle",
    );
    expect(cookies.get("lc_admin_session")).toBeUndefined();
    expect(cookies.get("lc-sb-auth")).toBeUndefined();
  });

  it("sends an aal1 backend response back to TOTP", async () => {
    const { deps } = depsWithAdminCookie(() =>
      jsonResponse(sessionResponse("aal1")),
    );

    expect(await requireAdminSession(deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/admin/mfa",
    });
  });

  it("shows no-access for a forbidden profile", async () => {
    const { deps } = depsWithAdminCookie(() =>
      jsonResponse(
        {
          error: {
            code: "forbidden",
            message: "You do not have permission to perform this action.",
            request_id: "req-forbidden",
          },
        },
        { status: 403 },
      ),
    );

    expect(await requireAdminSession(deps)).toMatchObject({
      ok: false,
      kind: "error",
      requestId: "req-forbidden",
    });
  });

  it("shows a recoverable unavailable state for a backend 503", async () => {
    const { deps } = depsWithAdminCookie(() =>
      jsonResponse(
        {
          error: {
            code: "dependency_unavailable",
            message: "The API is temporarily unavailable.",
            request_id: "req-503",
          },
        },
        { status: 503 },
      ),
    );

    expect(await requireAdminSession(deps)).toMatchObject({
      ok: false,
      kind: "error",
      requestId: "req-503",
    });
  });

  it("rejects a profile whose id does not match the signed cookie", async () => {
    const { deps } = depsWithAdminCookie(defaultBackend, "other-user");
    const result = await requireAdminSession(deps);

    expect(result).toEqual({
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    });
  });

  it("shows a recoverable state, not a sign-out, when Supabase is unavailable", async () => {
    const supabase = createFakeSupabase();
    supabase.getUser.mockResolvedValue({
      data: { user: null },
      error: { message: "Service unavailable", status: 503 },
    });
    const test = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });
    writeAdminSession(test.cookies, test.deps.sessionSecret, false, {
      v: 1,
      sub: TEST_USER.id,
      aal: "aal2",
      iat: NOW_SECONDS,
      exp: NOW_SECONDS + 43_200,
    });

    expect(await requireAdminSession(test.deps)).toMatchObject({
      ok: false,
      kind: "error",
    });
    expect(test.cookies.get("lc_admin_session")).toBeDefined();
  });

  it("redirects when Supabase no longer has a user", async () => {
    const supabase = createFakeSupabase();
    supabase.getUser.mockResolvedValue({ data: { user: null }, error: null });
    const test = createAuthTestDeps({
      supabase,
      respond: defaultBackend,
      now: NOW,
    });
    writeAdminSession(test.cookies, test.deps.sessionSecret, false, {
      v: 1,
      sub: TEST_USER.id,
      aal: "aal2",
      iat: NOW_SECONDS,
      exp: NOW_SECONDS + 43_200,
    });

    expect(await requireAdminSession(test.deps)).toEqual({
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    });
  });
});
