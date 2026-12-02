import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { createNextCookieStore } from "@/lib/auth/next-cookies";
import { hasSupabaseSessionCookie } from "@/lib/auth/supabase-cookies";
import { RequestResetForm, UpdatePasswordForm } from "./reset-forms";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Reset your password",
  robots: { index: false, follow: false },
};

type SearchParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export default async function ResetPasswordPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const code = first(params.code);
  const tokenHash = first(params.token_hash);
  const type = first(params.type);
  const expired = first(params.expired) === "1";

  if (code || tokenHash) {
    const query = new URLSearchParams({ next: "/admin/reset-password" });

    if (code) {
      query.set("code", code);
    }

    if (tokenHash) {
      query.set("token_hash", tokenHash);
    }

    if (type) {
      query.set("type", type);
    }

    redirect(`/auth/confirm?${query.toString()}`);
  }

  let cookieStore = null;

  try {
    cookieStore = await createNextCookieStore();
  } catch {
    cookieStore = null;
  }

  const hasRecoverySession = cookieStore
    ? hasSupabaseSessionCookie(cookieStore)
    : false;

  if (hasRecoverySession) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">
          Choose a new password
        </h1>
        <p className="text-sm text-muted">
          Use at least 12 characters. You will confirm an authenticator code
          next.
        </p>
        <UpdatePasswordForm />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">
        Reset your password
      </h1>
      <p className="text-sm text-muted">
        Enter your staff email address and we will send a reset link if an
        account exists.
      </p>
      {expired ? (
        <p
          role="status"
          className="rounded-md border border-border bg-card px-3 py-2 text-sm"
        >
          Your reset link has expired. Request a new one.
        </p>
      ) : null}
      <RequestResetForm />
      <p className="text-sm text-muted">
        <Link
          href="/admin/login"
          className="font-medium underline underline-offset-4"
        >
          Back to sign in
        </Link>
      </p>
    </div>
  );
}
