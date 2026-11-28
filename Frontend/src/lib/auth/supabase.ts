import "server-only";

import { createServerClient } from "@supabase/ssr";

import { isProduction, readSupabaseConfig } from "./config";
import type { BffCookieStore } from "./cookie-jar";
import { createSupabaseCookieMethods, SUPABASE_COOKIE_NAME } from "./supabase-cookies";

export type SupabaseServerClientOptions = {
  url?: string;
  publishableKey?: string;
  secureCookies?: boolean;
};

/**
 * Server-only Supabase client for the BFF. The session lives in host-only
 * HttpOnly cookies written by this adapter; no Supabase client is ever created
 * in the browser.
 */
export function createSupabaseServerClient(
  store: BffCookieStore,
  options: SupabaseServerClientOptions = {},
) {
  const configured = readSupabaseConfig();
  const url = options.url ?? configured.url;
  const publishableKey = options.publishableKey ?? configured.publishableKey;
  const secureCookies = options.secureCookies ?? isProduction();

  return createServerClient(url, publishableKey, {
    cookieOptions: { name: SUPABASE_COOKIE_NAME },
    cookies: createSupabaseCookieMethods(store, {
      secure: secureCookies,
    }),
    auth: {
      flowType: "pkce",
      detectSessionInUrl: false,
      autoRefreshToken: false,
      persistSession: true,
    },
  });
}
