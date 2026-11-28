import "server-only";

import { createAuthApi } from "./api";
import { isProduction, resolveAppUrl, resolveBffSecret } from "./config";
import { createNextCookieStore } from "./next-cookies";
import { createSupabaseServerClient } from "./supabase";
import { getFailedLoginThrottle } from "./throttle";
import type { AuthDeps } from "./types";

/** Build the per-request auth context. Never share it across requests. */
export async function createAuthDeps(): Promise<AuthDeps> {
  const secureCookies = isProduction();
  const cookieStore = await createNextCookieStore();

  return {
    supabase: createSupabaseServerClient(cookieStore, { secureCookies }),
    cookies: cookieStore,
    api: createAuthApi(),
    throttle: getFailedLoginThrottle(),
    now: () => new Date(),
    appUrl: resolveAppUrl(),
    secureCookies,
    sessionSecret: resolveBffSecret(),
  };
}
