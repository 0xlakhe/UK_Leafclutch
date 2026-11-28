import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { SubmitButton } from "@/components/submit-button";
import { getCurrentAdmin } from "@/lib/auth/current-admin";
import { signOutAction } from "./actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Admin",
  robots: { index: false, follow: false },
};

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

function format(value: string | null): string {
  if (!value) {
    return "Not recorded";
  }

  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? "Not recorded" : dateFormatter.format(date);
}

export default async function AdminHomePage() {
  const access = await getCurrentAdmin();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <main className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight">Admin panel</h1>
        <p role="alert" className="rounded-md border border-border bg-card p-4 text-sm">
          {access.message}
        </p>
        {access.requestId ? (
          <p className="text-xs text-muted">
            Request id:{" "}
            <span className="font-mono break-all">{access.requestId}</span>
          </p>
        ) : null}
      </main>
    );
  }

  const { profile, session } = access;

  return (
    <main className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
            Leafclutch UK admin
          </p>
          <h1 className="text-3xl font-semibold tracking-tight">
            Signed in as {profile.name}
          </h1>
          <p className="text-sm text-muted">
            This is the protected shell. Content management screens arrive in a
            later slice.
          </p>
        </div>
        <form action={signOutAction}>
          <SubmitButton pendingLabel="Signing out…">Sign out</SubmitButton>
        </form>
      </header>

      <section
        aria-labelledby="profile-heading"
        className="rounded-xl border border-border bg-card p-6"
      >
        <h2 id="profile-heading" className="text-lg font-semibold">
          Your profile
        </h2>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="font-medium text-muted">Email</dt>
            <dd className="mt-1 break-all">{profile.email}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Role</dt>
            <dd className="mt-1">{profile.role}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Authenticator enrolled</dt>
            <dd className="mt-1">{format(profile.mfa_enrolled_at)}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Last sign-in</dt>
            <dd className="mt-1">{format(profile.last_sign_in_at)}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Session assurance</dt>
            <dd className="mt-1 font-mono">{session.aal}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Idle session expires</dt>
            <dd className="mt-1">{format(session.idle_expires_at)}</dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
