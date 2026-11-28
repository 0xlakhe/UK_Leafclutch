import "server-only";

import type { components } from "@/lib/api/schema";

import { clearAuthCookies, currentAdminSession } from "./session";
import type { AuthDeps } from "./types";

type Profile = components["schemas"]["User"];
type Session = components["schemas"]["SessionInfo"];

export type AdminAccess =
  | { ok: true; profile: Profile; session: Session }
  | { ok: false; kind: "redirect"; to: string }
  | {
      ok: false;
      kind: "error";
      message: string;
      requestId?: string;
    };

/**
 * Resolve the signed admin cookie, the Supabase user and GET /auth/me.
 *
 * A 401 returns a redirect to /auth/session-expired, a route handler that can
 * write cookies; a React Server Component cannot clear cookies while
 * rendering. A response that is not aal2 sends the user back to /admin/mfa.
 */
export async function requireAdminSession(
  deps: AuthDeps,
): Promise<AdminAccess> {
  const admin = currentAdminSession(deps);

  if (!admin) {
    return {
      ok: false,
      kind: "redirect",
      to: "/admin/login?reason=expired",
    };
  }

  let token: string;

  try {
    const user = await deps.supabase.auth.getUser();

    if (user.error) {
      if (user.error.status === 401 || user.error.status === 403) {
        return {
          ok: false,
          kind: "redirect",
          to: "/auth/session-expired?reason=expired",
        };
      }

      return {
        ok: false,
        kind: "error",
        message:
          "The authentication service is temporarily unavailable. Try again shortly.",
      };
    }

    if (!user.data.user) {
      return {
        ok: false,
        kind: "redirect",
        to: "/auth/session-expired?reason=expired",
      };
    }

    const session = await deps.supabase.auth.getSession();
    token = session.data.session?.access_token ?? "";

    if (!token) {
      return {
        ok: false,
        kind: "redirect",
        to: "/auth/session-expired?reason=expired",
      };
    }
  } catch {
    return {
      ok: false,
      kind: "error",
      message:
        "The authentication service is temporarily unavailable. Try again shortly.",
    };
  }

  const me = await deps.api.getMe(token);

  if (!me.ok) {
    if (me.status === 401) {
      return {
        ok: false,
        kind: "redirect",
        to:
          me.error.code === "session_idle"
            ? "/auth/session-expired?reason=idle"
            : "/auth/session-expired?reason=expired",
      };
    }

    if (me.error.code === "mfa_required") {
      return { ok: false, kind: "redirect", to: "/admin/mfa" };
    }

    if (me.error.code === "forbidden") {
      return {
        ok: false,
        kind: "error",
        message: "You do not have access to the admin panel.",
        requestId: me.error.requestId,
      };
    }

    return {
      ok: false,
      kind: "error",
      message:
        "The admin panel is temporarily unavailable. Try again shortly.",
      requestId: me.error.requestId,
    };
  }

  if (me.data.session.aal !== "aal2") {
    return { ok: false, kind: "redirect", to: "/admin/mfa" };
  }

  if (me.data.user.id !== admin.sub) {
    return {
      ok: false,
      kind: "redirect",
      to: "/auth/session-expired?reason=expired",
    };
  }

  return {
    ok: true,
    profile: me.data.user,
    session: me.data.session,
  };
}

/**
 * Called from the /auth/session-expired route handler, where writing cookies is
 * allowed. Revokes the local Supabase session, clears both cookie sets and
 * returns the sign-in URL with a non-sensitive reason.
 */
export async function expireAdminSession(
  deps: AuthDeps,
  reason: "idle" | "expired",
): Promise<string> {
  try {
    await deps.supabase.auth.signOut({ scope: "local" });
  } catch {
    // Cookie clearing below is the guarantee that matters.
  }

  clearAuthCookies(deps);

  return `/admin/login?reason=${reason}`;
}
