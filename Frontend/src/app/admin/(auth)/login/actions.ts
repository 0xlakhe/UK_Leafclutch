"use server";

import { redirect } from "next/navigation";

import { createAuthDeps } from "@/lib/auth/deps";
import { assertSameOrigin } from "@/lib/auth/csrf";
import type { AuthFormState } from "@/lib/auth/form-state";
import { readBffRequestMeta } from "@/lib/auth/request";
import { signInWithPassword, type SignInResult } from "@/lib/auth/sign-in";

function message(result: Extract<SignInResult, { ok: false }>): string {
  switch (result.reason) {
    case "invalid_credentials":
      return "The email address or password is incorrect.";
    case "throttled": {
      const minutes = Math.max(
        1,
        Math.ceil((result.retryAfterSeconds ?? 900) / 60),
      );
      return `Too many failed attempts. Try again in ${minutes} minute${
        minutes === 1 ? "" : "s"
      }.`;
    }
    case "session_expired":
      return "Your session could not be started. Sign in again.";
    case "mfa_required":
      return "Two-factor authentication is required.";
    case "forbidden":
      return "This account does not have access to the admin panel.";
    case "conflict":
      return "Your staff profile could not be loaded. Contact an administrator.";
    default:
      return "Sign-in is temporarily unavailable. Try again shortly.";
  }
}

export async function signInAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Sign-in is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");

  if (!email || !password) {
    return { error: "Enter your email address and password." };
  }

  if (email.length > 320) {
    return { error: "Enter a valid email address." };
  }

  const result = await signInWithPassword(deps, {
    email,
    password,
    ip: meta.ip,
    userAgent: meta.userAgent,
  });

  if (!result.ok) {
    return { error: message(result) };
  }

  redirect(result.next);
}
