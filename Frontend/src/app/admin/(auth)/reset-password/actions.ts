"use server";

import { redirect } from "next/navigation";

import { assertSameOrigin } from "@/lib/auth/csrf";
import { createAuthDeps } from "@/lib/auth/deps";
import type { AuthFormState } from "@/lib/auth/form-state";
import {
  requestPasswordReset,
  updatePassword,
  type PasswordFailure,
} from "@/lib/auth/password-reset";
import { readBffRequestMeta } from "@/lib/auth/request";

function updateMessage(reason: PasswordFailure): string {
  switch (reason) {
    case "password_too_short":
      return "Use a password of at least 12 characters.";
    case "password_too_long":
      return "Use a password of no more than 128 characters.";
    case "password_mismatch":
      return "The two passwords do not match.";
    case "password_rejected":
      return "That password was not accepted. Use at least 12 characters and avoid common passwords.";
    case "session_expired":
      return "Your reset link has expired. Request a new one.";
    default:
      return "The password could not be updated. Try again shortly.";
  }
}

export async function requestResetAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Password reset is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const email = String(formData.get("email") ?? "").trim();

  if (!email) {
    return { error: "Enter your email address." };
  }

  const result = await requestPasswordReset(deps, { email });

  if (!result.ok) {
    return {
      error:
        result.reason === "rate_limited"
          ? "Too many reset emails have been requested. Try again later."
          : "The reset email could not be sent. Try again shortly.",
    };
  }

  return {
    notice:
      "If an account exists for that email address, a reset link is on its way. Check your inbox and spam folder.",
  };
}

export async function updatePasswordAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Password reset is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const password = String(formData.get("password") ?? "");
  const confirmPassword = String(formData.get("confirmPassword") ?? "");

  const result = await updatePassword(deps, { password, confirmPassword });

  if (!result.ok) {
    if (result.reason === "session_expired") {
      redirect("/admin/reset-password?expired=1");
    }

    return { error: updateMessage(result.reason) };
  }

  redirect(result.next);
}
