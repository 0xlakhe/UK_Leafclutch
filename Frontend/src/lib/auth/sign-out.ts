import "server-only";

import { auditAuthFailureOrEvent } from "./audit";
import { clearAuthCookies } from "./session";
import type { AuthDeps } from "./types";

/**
 * Sign out the Supabase session and the BFF admin session, then audit
 * auth.sign_out. The email is captured before sign-out and only its hash is
 * sent. Cookie clearing happens even if Supabase is unreachable.
 */
export async function signOutAdmin(
  deps: AuthDeps,
  input: { ip?: string | null; userAgent?: string | null },
): Promise<void> {
  let email: string | null = null;
  let userId: string | null = null;

  try {
    const user = await deps.supabase.auth.getUser();
    email = user.data.user?.email ?? null;
    userId = user.data.user?.id ?? null;
  } catch {
    // A missing user still clears local session material below.
  }

  try {
    await deps.supabase.auth.signOut();
  } catch {
    // Network failure must not leave the browser holding the admin cookie.
  }

  await auditAuthFailureOrEvent(deps, {
    event: "sign_out",
    email,
    userId,
    ip: input.ip,
    userAgent: input.userAgent,
  });

  clearAuthCookies(deps);
}
