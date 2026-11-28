import { NextResponse, type NextRequest } from "next/server";

import { handleAuthConfirm } from "@/lib/auth/confirm";
import { createNextCookieStore } from "@/lib/auth/next-cookies";
import { isProduction } from "@/lib/auth/config";
import { createSupabaseServerClient } from "@/lib/auth/supabase";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest): Promise<NextResponse> {
  const params = request.nextUrl.searchParams;
  const store = await createNextCookieStore();
  const supabase = createSupabaseServerClient(store, {
    secureCookies: isProduction(),
  });

  const result = await handleAuthConfirm(
    { supabase },
    {
      code: params.get("code"),
      tokenHash: params.get("token_hash"),
      type: params.get("type"),
      next: params.get("next"),
    },
  );

  const response = NextResponse.redirect(
    new URL(result.redirect, request.url),
    303,
  );
  response.headers.set("Cache-Control", "no-store");
  response.headers.set("Referrer-Policy", "no-referrer");

  return response;
}
