import { describe, expect, it } from "vitest";

import {
  adminSessionCookieName,
  adminSessionCookieOptions,
  clearAdminSession,
  readAdminSession,
  signAdminSession,
  verifyAdminSession,
  writeAdminSession,
} from "./admin-session";
import { createMemoryCookieStore, type BffCookieOptions } from "./cookie-jar";

const SECRET = "test-bff-session-secret";
const NOW = 1_800_000_000;

function payload(overrides: Partial<Parameters<typeof signAdminSession>[0]> = {}) {
  return {
    v: 1 as const,
    sub: "2f3b1c6e-8a4d-4f0e-9c1a-7d2e5b8f0a11",
    aal: "aal2" as const,
    iat: NOW,
    exp: NOW + 3_600,
    ...overrides,
  };
}

describe("admin session cookie", () => {
  it("uses HttpOnly, Secure in production, SameSite=Lax, Path=/ and no Domain", () => {
    expect(adminSessionCookieOptions(true, 900)).toEqual({
      httpOnly: true,
      secure: true,
      sameSite: "lax",
      path: "/",
      maxAge: 900,
    });
    expect("domain" in adminSessionCookieOptions(true, 900)).toBe(false);

    expect(adminSessionCookieOptions(false, 900)).toMatchObject({
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
    });
    expect("domain" in adminSessionCookieOptions(false, 900)).toBe(false);
  });

  it("uses the __Host prefix only with Secure cookies", () => {
    expect(adminSessionCookieName(true)).toBe("__Host-lc_admin_session");
    expect(adminSessionCookieName(false)).toBe("lc_admin_session");
  });

  it("signs and verifies a payload", () => {
    const value = signAdminSession(payload(), SECRET);

    expect(verifyAdminSession(value, SECRET, NOW + 1)).toEqual(payload());

    const body = value.split(".")[1] ?? "";
    const decoded = JSON.parse(
      Buffer.from(body, "base64url").toString("utf8"),
    ) as Record<string, unknown>;

    expect(Object.keys(decoded).sort()).toEqual([
      "aal",
      "exp",
      "iat",
      "sub",
      "v",
    ]);
  });

  it("rejects tampered, expired and wrongly signed values", () => {
    const value = signAdminSession(payload(), SECRET);
    const [prefix, body, signature] = value.split(".");

    expect(
      verifyAdminSession(`${prefix}.${body}.${signature}x`, SECRET, NOW),
    ).toBeNull();
    expect(verifyAdminSession(value, `${SECRET}-wrong`, NOW)).toBeNull();
    expect(verifyAdminSession(value, SECRET, NOW + 3_601)).toBeNull();
    expect(verifyAdminSession("not-a-cookie", SECRET, NOW)).toBeNull();
    expect(verifyAdminSession(`${prefix}.${body}.`, SECRET, NOW)).toBeNull();
  });

  it("writes and reads only the admin cookie, never a Supabase token", () => {
    const store = createMemoryCookieStore();
    writeAdminSession(store, SECRET, false, payload());

    const cookie = store.get("lc_admin_session");

    expect(cookie).toBeDefined();
    expect(cookie?.value).not.toContain("access_token");
    expect(cookie?.value).not.toContain("refresh_token");
    expect(readAdminSession(store, SECRET, false, NOW + 1)?.sub).toBe(
      payload().sub,
    );
    expect(readAdminSession(store, SECRET, true, NOW + 1)).toBeNull();
  });

  it("clears a __Host- cookie with Secure and no Domain", () => {
    const calls: Array<{
      name: string;
      value: string;
      options: BffCookieOptions;
    }> = [];
    const store = {
      get: () => undefined,
      getAll: () => [],
      set: (name: string, value: string, options: BffCookieOptions) => {
        calls.push({ name, value, options });
      },
      delete: () => {
        throw new Error("delete() must not be used for a __Host- cookie");
      },
    };

    clearAdminSession(store, true);

    expect(calls).toEqual([
      {
        name: "__Host-lc_admin_session",
        value: "",
        options: {
          httpOnly: true,
          secure: true,
          sameSite: "lax",
          path: "/",
          maxAge: 0,
        },
      },
    ]);
    expect("domain" in (calls[0]?.options ?? {})).toBe(false);
  });
});
