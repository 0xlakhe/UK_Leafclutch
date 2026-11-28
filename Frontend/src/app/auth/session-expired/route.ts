import { NextResponse, type NextRequest } from "next/server";

import { createAuthDeps } from "@/lib/auth/deps";
import { expireAdminSession } from "@/lib/auth/guard";

export const dynamic = "force-dynamic";

/**
 * A server component cannot clear cookies while rendering, so the admin guard
 * sends an expired or idle session here. This route clears both cookie sets and
 * redirects to the sign-in page; it never renders a token.
 */
export async function GET(request: NextRequest): Promise<NextResponse> {
  const reason =
    request.nextUrl.searchParams.get("reason") === "idle" ? "idle" : "expired";

  const deps = await createAuthDeps();
  const destination = await expireAdminSession(deps, reason);

  const response = NextResponse.redirect(
    new URL(destination, request.url),
    303,
  );
  response.headers.set("Cache-Control", "no-store");
  response.headers.set("Referrer-Policy", "no-referrer");

  return response;
}
