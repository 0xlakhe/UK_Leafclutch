import "server-only";

import { cache } from "react";

import { createServerClient, type ServerClientOptions } from "@/lib/api/server";
import type { components } from "@/lib/api/schema";
import { createAuthDeps } from "@/lib/auth/deps";
import { getCurrentAdmin } from "@/lib/auth/current-admin";

type Profile = components["schemas"]["User"];
type Session = components["schemas"]["SessionInfo"];

export type AdminAccessWithApi =
  | {
      ok: true;
      profile: Profile;
      session: Session;
      client: ReturnType<typeof createServerClient>;
    }
  | { ok: false; kind: "redirect"; to: string }
  | {
      ok: false;
      kind: "error";
      message: string;
      requestId?: string;
    };

/**
 * The protected layout already resolves the signed profile. Pages and server
 * actions use this cached result plus the Supabase access token, which stays on
 * the server and is injected into the typed Bearer client only.
 */
export const getAdminAccess = cache(async (): Promise<AdminAccessWithApi> => {
  const access = await getCurrentAdmin();

  if (!access.ok) {
    return access;
  }

  let token: string | undefined;

  try {
    const deps = await createAuthDeps();
    const session = await deps.supabase.auth.getSession();

    if (session.error) {
      return {
        ok: false,
        kind: "redirect",
        to: "/auth/session-expired?reason=expired",
      };
    }

    token = session.data.session?.access_token;
  } catch {
    return {
      ok: false,
      kind: "error",
      message:
        "The authentication service is temporarily unavailable. Try again shortly.",
    };
  }

  if (!token) {
    return {
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    };
  }

  let client: ReturnType<typeof createServerClient>;

  try {
    client = createServerClient({ token } satisfies ServerClientOptions);
  } catch {
    return {
      ok: false,
      kind: "error",
      message:
        "The admin API is not configured. Check API_ORIGIN on the server.",
    };
  }

  return {
    ok: true,
    profile: access.profile,
    session: access.session,
    client,
  };
});
