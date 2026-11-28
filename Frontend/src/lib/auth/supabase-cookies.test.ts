import { describe, expect, it } from "vitest";

import { createMemoryCookieStore } from "./cookie-jar";
import {
  clearSupabaseCookies,
  createSupabaseCookieMethods,
  hasSupabaseSessionCookie,
  SUPABASE_COOKIE_MAX_AGE,
  SUPABASE_COOKIE_NAME,
} from "./supabase-cookies";
import { supabaseCookieOptions } from "./supabase-cookie-constants";

describe("Supabase session cookie adapter", () => {
  it("forces HttpOnly, Secure in production, SameSite=Lax, Path=/ and no Domain", () => {
    const store = createMemoryCookieStore();
    const methods = createSupabaseCookieMethods(store, { secure: true });

    methods.setAll([
      {
        name: SUPABASE_COOKIE_NAME,
        value: "base64-session-material",
        options: { maxAge: 60 * 60 * 24 * 400 },
      },
    ]);

    expect(store.optionsOf(SUPABASE_COOKIE_NAME)).toEqual({
      httpOnly: true,
      secure: true,
      sameSite: "lax",
      path: "/",
      maxAge: SUPABASE_COOKIE_MAX_AGE,
    });
    expect("domain" in (store.optionsOf(SUPABASE_COOKIE_NAME) ?? {})).toBe(
      false,
    );
  });

  it("keeps non-production cookies non-Secure", () => {
    const store = createMemoryCookieStore();
    const methods = createSupabaseCookieMethods(store, { secure: false });

    methods.setAll([
      { name: "lc-sb-auth.0", value: "chunk", options: { maxAge: 300 } },
    ]);

    expect(store.optionsOf("lc-sb-auth.0")?.secure).toBe(false);
    expect(store.optionsOf("lc-sb-auth.0")?.maxAge).toBe(300);
  });

  it("shares one capped flag definition with the proxy", () => {
    expect(supabaseCookieOptions(true, 60 * 60 * 24 * 400)).toEqual({
      httpOnly: true,
      secure: true,
      sameSite: "lax",
      path: "/",
      maxAge: SUPABASE_COOKIE_MAX_AGE,
    });
    expect("domain" in supabaseCookieOptions(false, 60)).toBe(false);
  });

  it("deletes cookies when Supabase sends maxAge 0", () => {
    const store = createMemoryCookieStore({ [SUPABASE_COOKIE_NAME]: "old" });
    const methods = createSupabaseCookieMethods(store, { secure: true });

    methods.setAll([
      { name: SUPABASE_COOKIE_NAME, value: "", options: { maxAge: 0 } },
    ]);

    expect(store.get(SUPABASE_COOKIE_NAME)).toBeUndefined();
  });

  it("does not treat a PKCE verifier as a recovery session", () => {
    const store = createMemoryCookieStore({
      "lc-sb-auth-flow-abc-code-verifier": "verifier",
      "lc-sb-auth-flows-code-verifier": "[]",
    });

    expect(hasSupabaseSessionCookie(store)).toBe(false);

    store.set("lc-sb-auth.0", "chunk", {
      httpOnly: true,
      secure: false,
      sameSite: "lax",
      path: "/",
      maxAge: 60,
    });

    expect(hasSupabaseSessionCookie(store)).toBe(true);
  });

  it("returns every cookie to the Supabase reader and clears only its own", () => {
    const store = createMemoryCookieStore({
      [SUPABASE_COOKIE_NAME]: "session",
      "lc-sb-auth.0": "chunk",
      "lc-sb-auth-flow-abc-code-verifier": "verifier",
      lc_admin_session: "admin",
      unrelated: "keep",
    });
    const methods = createSupabaseCookieMethods(store, { secure: false });

    expect(methods.getAll()).toHaveLength(5);

    clearSupabaseCookies(store);

    expect(store.get(SUPABASE_COOKIE_NAME)).toBeUndefined();
    expect(store.get("lc-sb-auth.0")).toBeUndefined();
    expect(store.get("lc-sb-auth-flow-abc-code-verifier")).toBeUndefined();
    expect(store.get("lc_admin_session")?.value).toBe("admin");
    expect(store.get("unrelated")?.value).toBe("keep");
  });
});
