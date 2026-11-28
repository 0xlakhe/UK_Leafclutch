import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import {
  SUPABASE_COOKIE_MAX_AGE,
  SUPABASE_COOKIE_NAME,
  supabaseCookieMaxAge,
  supabaseCookieOptions,
} from "@/lib/auth/supabase-cookie-constants";

/**
 * Refresh the Supabase session on admin requests, where a route handler can
 * write the new cookies. Server components cannot write cookies while
 * rendering, so without this an access token that expires after one hour
 * would end the admin session even though the refresh token is still valid.
 *
 * The adapter forces the same flags as the server client in
 * `src/lib/auth/supabase-cookies.ts`.
 */
export async function proxy(request: NextRequest): Promise<NextResponse> {
  const url = process.env.SUPABASE_URL?.trim();
  const publishableKey = process.env.SUPABASE_PUBLISHABLE_KEY?.trim();

  if (!url || !publishableKey) {
    return NextResponse.next();
  }

  const secure = process.env.NODE_ENV === "production";
  let response = NextResponse.next({ request });

  const supabase = createServerClient(url, publishableKey, {
    cookieOptions: { name: SUPABASE_COOKIE_NAME },
    auth: {
      flowType: "pkce",
      detectSessionInUrl: false,
      autoRefreshToken: false,
      persistSession: true,
    },
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet, headers) {
        for (const { name, value } of cookiesToSet) {
          request.cookies.set(name, value);
        }

        response = NextResponse.next({ request });

        for (const { name, value, options } of cookiesToSet) {
          const maxAge = supabaseCookieMaxAge(options);

          response.cookies.set(
            name,
            value,
            supabaseCookieOptions(
              secure,
              Math.min(maxAge, SUPABASE_COOKIE_MAX_AGE),
            ),
          );
        }

        for (const [key, value] of Object.entries(headers)) {
          response.headers.set(key, value);
        }
      },
    },
  });

  try {
    await supabase.auth.getSession();
  } catch {
    // A refresh failure is handled by the admin guard on the rendered page.
  }

  response.headers.set(
    "Cache-Control",
    "private, no-cache, no-store, must-revalidate, max-age=0",
  );

  return response;
}

export const config = {
  matcher: ["/admin/:path*"],
};
