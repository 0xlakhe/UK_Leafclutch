import "server-only";

import type { BffCookieStore } from "./cookie-jar";
import {
  SUPABASE_COOKIE_MAX_AGE,
  SUPABASE_COOKIE_NAME,
  supabaseCookieMaxAge,
  supabaseCookieOptions,
} from "./supabase-cookie-constants";

export { SUPABASE_COOKIE_MAX_AGE, SUPABASE_COOKIE_NAME };

export type SupabaseCookieToSet = {
  name: string;
  value: string;
  options?: {
    maxAge?: number;
    expires?: Date;
    [key: string]: unknown;
  };
};

export type SupabaseCookieMethods = {
  getAll(): { name: string; value: string }[];
  setAll(cookies: SupabaseCookieToSet[]): void;
};

/**
 * @supabase/ssr cookie storage with the BFF's flags forced on every write:
 * HttpOnly, Secure in production, SameSite=Lax, Path=/ and host-only (no
 * Domain). The value is Supabase's base64url-encoded, chunked session; browser
 * JavaScript cannot read it, and it is never rendered into HTML.
 */
export function createSupabaseCookieMethods(
  store: BffCookieStore,
  options: { secure: boolean },
): SupabaseCookieMethods {
  return {
    getAll() {
      return store.getAll().map(({ name, value }) => ({ name, value }));
    },
    setAll(cookies) {
      for (const cookie of cookies) {
        const maxAge = supabaseCookieMaxAge(cookie.options);

        if (maxAge === 0) {
          store.set(
            cookie.name,
            "",
            supabaseCookieOptions(options.secure, 0),
          );
          continue;
        }

        store.set(
          cookie.name,
          cookie.value,
          supabaseCookieOptions(options.secure, maxAge),
        );
      }
    },
  };
}

/** Remove the Supabase session and PKCE cookies without touching other cookies. */
export function clearSupabaseCookies(
  store: BffCookieStore,
  options: { secure: boolean } = { secure: false },
): void {
  for (const cookie of store.getAll()) {
    if (cookie.name.startsWith(SUPABASE_COOKIE_NAME)) {
      store.set(
        cookie.name,
        "",
        supabaseCookieOptions(options.secure, 0),
      );
    }
  }
}

/** True when the name is the Supabase session cookie or one of its chunks. */
function isSessionCookieName(name: string): boolean {
  if (name === SUPABASE_COOKIE_NAME) {
    return true;
  }

  if (!name.startsWith(`${SUPABASE_COOKIE_NAME}.`)) {
    return false;
  }

  return /^\.\d+$/.test(name.slice(SUPABASE_COOKIE_NAME.length));
}

/** True when a Supabase session cookie is present. Never inspects values. */
export function hasSupabaseSessionCookie(store: BffCookieStore): boolean {
  return store.getAll().some((cookie) => isSessionCookieName(cookie.name));
}
