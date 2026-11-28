/** Shared by the Next.js proxy and the server-only cookie adapter. */
export const SUPABASE_COOKIE_NAME = "lc-sb-auth";

/** Supabase sessions are time-boxed to seven days in the backend settings. */
export const SUPABASE_COOKIE_MAX_AGE = 60 * 60 * 24 * 7;

/**
 * Cap Supabase's cookie lifetime to the session timebox. A maxAge of 0 is a
 * deletion and is preserved.
 */
export function supabaseCookieMaxAge(options?: {
  maxAge?: number;
  expires?: Date;
}): number {
  if (typeof options?.maxAge === "number") {
    return Math.max(
      0,
      Math.min(Math.floor(options.maxAge), SUPABASE_COOKIE_MAX_AGE),
    );
  }

  if (options?.expires instanceof Date) {
    const seconds = Math.floor((options.expires.getTime() - Date.now()) / 1_000);

    return Math.max(0, Math.min(seconds, SUPABASE_COOKIE_MAX_AGE));
  }

  return SUPABASE_COOKIE_MAX_AGE;
}

export type SharedSupabaseCookieOptions = {
  httpOnly: true;
  secure: boolean;
  sameSite: "lax";
  path: "/";
  maxAge: number;
};

/** One definition of the flags for the server adapter and the proxy. */
export function supabaseCookieOptions(
  secure: boolean,
  maxAge: number,
): SharedSupabaseCookieOptions {
  return {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: Math.max(
      0,
      Math.min(Math.floor(maxAge), SUPABASE_COOKIE_MAX_AGE),
    ),
  };
}
