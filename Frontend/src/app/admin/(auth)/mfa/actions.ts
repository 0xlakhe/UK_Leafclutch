"use server";

import { redirect } from "next/navigation";

import { assertSameOrigin } from "@/lib/auth/csrf";
import { createAuthDeps } from "@/lib/auth/deps";
import type { EnrolmentFormState } from "@/lib/auth/form-state";
import {
  finishAdminSession,
  startTotpEnrolment,
  verifyTotp,
  type VerifyResult,
} from "@/lib/auth/mfa";
import { readBffRequestMeta } from "@/lib/auth/request";

function verifyMessage(result: Extract<VerifyResult, { ok: false }>): string {
  switch (result.reason) {
    case "code_invalid":
      return "That code was not accepted. Check your authenticator app and try again.";
    case "factor_missing":
      return "That authenticator setup is no longer available. Start setup again.";
    case "no_session":
      return "Your sign-in session expired. Sign in again.";
    case "session_expired":
      return "Your session expired before the admin session could start. Sign in again.";
    case "mfa_required":
      return "Two-factor authentication must be completed first.";
    case "forbidden":
      return "This account does not have access to the admin panel.";
    case "conflict":
      return "Your staff profile could not be loaded. Contact an administrator.";
    default:
      return "Two-factor verification is temporarily unavailable. Try again shortly.";
  }
}

export async function startEnrolmentAction(): Promise<EnrolmentFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Two-factor setup is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const result = await startTotpEnrolment(deps);

  if (!result.ok) {
    return {
      error:
        result.reason === "already_enrolled"
          ? "An authenticator app is already set up. Enter its code below."
          : result.reason === "no_session"
            ? "Your sign-in session expired. Sign in again."
            : "Authenticator setup is temporarily unavailable. Try again shortly.",
    };
  }

  return {
    enrolment: {
      factorId: result.factorId,
      secret: result.secret,
      qrCode: result.qrCode,
      uri: result.uri,
    },
  };
}

export async function verifyTotpAction(
  _previous: EnrolmentFormState,
  formData: FormData,
): Promise<EnrolmentFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "Two-factor verification is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const factorId = String(formData.get("factorId") ?? "").trim();
  const code = String(formData.get("code") ?? "").trim();

  if (!factorId) {
    return { error: "Start authenticator setup again." };
  }

  const result = await verifyTotp(deps, { factorId, code });

  if (!result.ok) {
    return { error: verifyMessage(result) };
  }

  redirect("/admin");
}

export async function finishSessionAction(): Promise<EnrolmentFormState> {
  const meta = await readBffRequestMeta();

  let deps;

  try {
    deps = await createAuthDeps();
  } catch {
    return {
      error: "The admin session is not configured. Contact the site administrator.",
    };
  }

  assertSameOrigin(meta, deps.appUrl);

  const result = await finishAdminSession(deps);

  if (!result.ok) {
    return { error: verifyMessage(result) };
  }

  redirect("/admin");
}
