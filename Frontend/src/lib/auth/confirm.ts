import "server-only";

import type { AuthDeps } from "./types";

export type EmailOtpType =
  | "signup"
  | "invite"
  | "magiclink"
  | "recovery"
  | "email_change"
  | "email";

const EMAIL_OTP_TYPES: readonly EmailOtpType[] = [
  "signup",
  "invite",
  "magiclink",
  "recovery",
  "email_change",
  "email",
];

export function isEmailOtpType(value: string | null): value is EmailOtpType {
  return value !== null && (EMAIL_OTP_TYPES as readonly string[]).includes(value);
}

/**
 * Only same-origin admin paths are valid post-confirmation destinations.
 * Rejects absolute URLs, protocol-relative URLs and path traversal.
 */
export function safeNextPath(next: string | null): string | null {
  if (!next || !next.startsWith("/admin")) {
    return null;
  }

  if (
    next.startsWith("//") ||
    next.includes("\\") ||
    next.includes("\n") ||
    next.includes("\r")
  ) {
    return null;
  }

  let url: URL;

  try {
    url = new URL(next, "https://bff.invalid");
  } catch {
    return null;
  }

  if (url.origin !== "https://bff.invalid") {
    return null;
  }

  if (url.pathname !== "/admin" && !url.pathname.startsWith("/admin/")) {
    return null;
  }

  return `${url.pathname}${url.search}`;
}

/**
 * Handles /auth/confirm callbacks. The Supabase verification code or
 * token_hash is exchanged on the server; no token is rendered or stored in
 * browser state.
 */
export async function handleAuthConfirm(
  deps: Pick<AuthDeps, "supabase">,
  input: {
    code?: string | null;
    tokenHash?: string | null;
    type?: string | null;
    next?: string | null;
  },
): Promise<{ redirect: string }> {
  const next = safeNextPath(input.next ?? null);
  const target = next ?? "/admin/login?status=confirmed";

  try {
    if (input.code) {
      const { error } = await deps.supabase.auth.exchangeCodeForSession(
        input.code,
      );

      return error
        ? { redirect: "/admin/login?error=confirm" }
        : { redirect: target };
    }

    if (input.tokenHash && isEmailOtpType(input.type ?? null)) {
      const type = input.type as EmailOtpType;
      const { error } = await deps.supabase.auth.verifyOtp({
        token_hash: input.tokenHash,
        type,
      });

      return error
        ? { redirect: "/admin/login?error=confirm" }
        : { redirect: target };
    }

    return { redirect: "/admin/login?error=confirm" };
  } catch {
    return { redirect: "/admin/login?error=confirm" };
  }
}
