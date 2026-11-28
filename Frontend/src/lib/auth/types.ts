import type { SupabaseClient } from "@supabase/supabase-js";

import type { AuthApi } from "./api";
import type { BffCookieStore } from "./cookie-jar";
import type { FailedLoginThrottle } from "./throttle";

export type SupabaseAuthPort = SupabaseClient["auth"];

export type AuthDeps = {
  /** Server-created Supabase client bound to this request's cookie store. */
  supabase: SupabaseClient;
  cookies: BffCookieStore;
  api: AuthApi;
  throttle: FailedLoginThrottle;
  now: () => Date;
  appUrl: string;
  secureCookies: boolean;
  sessionSecret: string;
};
