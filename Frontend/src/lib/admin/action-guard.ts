import "server-only";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { assertSameOrigin } from "@/lib/auth/csrf";
import { createAuthDeps } from "@/lib/auth/deps";
import { readBffRequestMeta } from "@/lib/auth/request";
import {
  errorState,
  type AdminActionState,
} from "./action-state";
import { getAdminAccess, type AdminAccessWithApi } from "./access";

export type BeginActionResult =
  | { ok: true; access: AdminAccessWithApi & { ok: true } }
  | { ok: false; state: AdminActionState };

/**
 * Runs before every form action reads FormData: same-origin first, then the
 * signed admin session and the server-only Bearer client. The browser never
 * receives the token.
 */
export async function beginContentAction(): Promise<BeginActionResult> {
  let appUrl: string;

  try {
    const deps = await createAuthDeps();
    appUrl = deps.appUrl;
  } catch {
    return {
      ok: false,
      state: errorState({
        kind: "unavailable",
        code: "configuration_error",
        message:
          "The admin API is not configured. Check API_ORIGIN and the BFF secrets on the server.",
      }),
    };
  }

  try {
    const meta = await readBffRequestMeta();
    assertSameOrigin(meta, appUrl);
  } catch {
    return {
      ok: false,
      state: errorState({
        kind: "forbidden",
        code: "csrf_rejected",
        message:
          "The request did not come from this site. Reload the page and try again.",
      }),
    };
  }

  const access = await getAdminAccess();

  if (!access.ok) {
    if (access.kind === "redirect") {
      return {
        ok: false,
        state: errorState({
          kind: "session",
          code: "session_expired",
          message: "Your session expired. Sign in again.",
          redirectTo: access.to,
        }),
      };
    }

    return {
      ok: false,
      state: errorState({
        kind: "unavailable",
        code: "unavailable",
        message: access.message,
        requestId: access.requestId,
      }),
    };
  }

  return { ok: true, access };
}

export function finishAction(
  state: AdminActionState,
  options: {
    redirectTo?: string;
    revalidate?: string[];
  } = {},
): AdminActionState {
  if (state.status === "error" && state.issue.redirectTo) {
    redirect(state.issue.redirectTo);
  }

  if (state.status === "success") {
    for (const path of options.revalidate ?? []) {
      revalidatePath(path);
    }

    const target = state.redirectTo ?? options.redirectTo;

    if (target) {
      redirect(target);
    }
  }

  return state;
}
