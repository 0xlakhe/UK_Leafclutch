import type { Metadata } from "next";
import Link from "next/link";

import { FormNotice } from "@/components/form-fields";
import { LoginForm } from "./login-form";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Sign in",
  robots: { index: false, follow: false },
};

type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function notice(params: SearchParams): {
  message?: string;
  tone: "notice" | "error";
} {
  const reason = first(params.reason);
  const status = first(params.status);
  const error = first(params.error);

  if (reason === "idle") {
    return {
      message:
        "You were signed out after 12 hours of inactivity. Sign in again.",
      tone: "notice",
    };
  }

  if (reason === "expired") {
    return { message: "Your session expired. Sign in again.", tone: "notice" };
  }

  if (status === "signed-out") {
    return { message: "You have been signed out.", tone: "notice" };
  }

  if (status === "confirmed") {
    return {
      message: "Your email address is confirmed. Sign in to continue.",
      tone: "notice",
    };
  }

  if (error === "confirm") {
    return {
      message:
        "That confirmation link is invalid or has expired. Request a new email or sign in.",
      tone: "error",
    };
  }

  return { tone: "notice" };
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const message = notice(params);

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
        <p className="text-sm text-muted">
          Staff access only. You will be asked for an authenticator code after
          your password.
        </p>
      </div>

      {message.message ? (
        <FormNotice
          message={message.tone === "error" ? undefined : message.message}
        />
      ) : null}
      {message.tone === "error" && message.message ? (
        <p
          role="alert"
          className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
        >
          {message.message}
        </p>
      ) : null}

      <LoginForm />

      <p className="text-sm text-muted">
        <Link
          href="/admin/reset-password"
          className="font-medium underline underline-offset-4"
        >
          Forgotten your password?
        </Link>
      </p>
    </div>
  );
}
