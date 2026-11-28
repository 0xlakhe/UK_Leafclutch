"use server";

import { redirect } from "next/navigation";

import { assertSameOrigin } from "@/lib/auth/csrf";
import { createAuthDeps } from "@/lib/auth/deps";
import type { AuthFormState } from "@/lib/auth/form-state";
import {
  acceptInviteAndSignIn,
  type AcceptFailure,
} from "@/lib/auth/invite";
import { readBffRequestMeta } from "@/lib/auth/request";

function message(reason: AcceptFailure, accepted?: boolean): string {
  if (accepted && reason === "invalid_credentials") {
    return "Your invite was accepted, but sign-in failed. Go to the sign-in page and use your new password.";
  }

  switch (reason) {
    case "password_too_short":
      return "Use a password of at least 12 characters.";
    case "password_too_long":
      return "Use a password of no more than 128 characters.";
    case "password_mismatch":
      return "The two passwords do not match.";
    case "not_found":
      return "This invite link is not valid. Ask an administrator for a new invite.";
    case "gone":
      return "This invite has expired or been revoked. Ask an administrator for a new invite.";
    case "email_conflict":
      return "An account already exists for this email address. Sign in or ask an administrator for help.";
    case "invalid":
      return "The invite details are not valid. Ask an administrator for a new invite.";
    case "throttled":
      return "Too many failed attempts. Wait a few minutes, then sign in.";
    case "unavailable":
      return "Invite acceptance is temporarily unavailable. Try again shortly.";
    case "conflict":
      return "The invite could not be accepted in its current state. Ask an administrator for help.";
    case "session_expired":
      return "Your invite was accepted, but the session could not be started. Sign in again.";
    case "mfa_required":
      return "Your invite was accepted. Sign in and finish authenticator setup.";
    case "forbidden":
      return "This account does not have access to the admin panel.";
    default:
      return "Your invite was accepted, but sign-in failed. Sign in again with your new password.";
  }
}

export async function acceptInviteAction(
  _previous: AuthFormState,
  formData: FormData,
): Promise<AuthFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Invite acceptance is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const token = String(formData.get("token") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const confirmPassword = String(formData.get("confirmPassword") ?? "");

  if (!token) {
    return {
      error: "This invite link is missing its token. Ask an administrator for a new invite.",
    };
  }

  const result = await acceptInviteAndSignIn(deps, {
    token,
    password,
    confirmPassword,
    ip: meta.ip,
    userAgent: meta.userAgent,
  });

  if (!result.ok) {
    return { error: message(result.reason, result.accepted) };
  }

  redirect(result.next);
}
