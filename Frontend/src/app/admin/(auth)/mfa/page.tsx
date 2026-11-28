import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { createAuthDeps } from "@/lib/auth/deps";
import { getMfaState } from "@/lib/auth/mfa";
import {
  MfaEnrolForm,
  MfaFinishForm,
  MfaVerifyForm,
} from "./mfa-forms";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Two-factor authentication",
  robots: { index: false, follow: false },
};

export default async function MfaPage() {
  let state;

  try {
    const deps = await createAuthDeps();
    state = await getMfaState(deps);
  } catch {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Two-factor authentication
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          Two-factor authentication is not configured. Contact the site
          administrator.
        </p>
        <Link
          href="/admin/login"
          className="text-sm font-medium underline underline-offset-4"
        >
          Back to sign in
        </Link>
      </div>
    );
  }

  if (state.kind === "no_session") {
    redirect("/admin/login?reason=expired");
  }

  if (state.kind === "aal2") {
    redirect("/admin");
  }

  if (state.kind === "error") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Two-factor authentication
        </h1>
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          Two-factor authentication is temporarily unavailable. Try again
          shortly.
        </p>
        <Link
          href="/admin/login?reason=expired"
          className="text-sm font-medium underline underline-offset-4"
        >
          Sign in again
        </Link>
      </div>
    );
  }

  if (state.kind === "finish") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Finish signing in
        </h1>
        <p className="text-sm text-muted">
          Your authenticator code was accepted. Finish starting the admin
          session.
        </p>
        <MfaFinishForm />
      </div>
    );
  }

  if (state.kind === "challenge") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Enter your authenticator code
        </h1>
        <p className="text-sm text-muted">
          Open your authenticator app and enter the current six-digit code for
          this account.
        </p>
        <MfaVerifyForm factorId={state.factorId} />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">
        Set up two-factor authentication
      </h1>
      <p className="text-sm text-muted">
        Admin access needs an authenticator app. Start setup, scan the QR code
        or enter the key, then confirm the six-digit code.
      </p>
      <MfaEnrolForm />
    </div>
  );
}
