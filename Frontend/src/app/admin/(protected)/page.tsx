import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import {
  COLLECTION_ORDER,
  collectionMeta,
} from "@/lib/admin/collections";
import { getCurrentAdmin } from "@/lib/auth/current-admin";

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
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Dashboard
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">
          Signed in as {profile.name}
        </h1>
        <p className="max-w-3xl text-sm text-muted">
          Review drafts, run the content lifecycle and open an authenticated staff
          preview. Publishing, rollback, delete, ordering and approvals stay
          Admin-only and are checked again by FastAPI.
        </p>
      </header>

      <section
        aria-labelledby="content-collections-heading"
        className="space-y-4"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="content-collections-heading" className="text-xl font-semibold">
            Content collections
          </h2>
          <Link
            href="/admin/content"
            className="inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4"
          >
            Browse content
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {COLLECTION_ORDER.map((collection) => {
            const meta = collectionMeta(collection);

            return (
              <Link
                key={collection}
                href={`/admin/content/${collection}`}
                className="rounded-xl border border-border bg-card p-4 focus-visible:outline-2 focus-visible:outline-offset-2 hover:border-foreground/40"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold">{meta.label}</h3>
                  {meta.fixed ? (
                    <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted">
                      Fixed
                    </span>
                  ) : null}
                </div>
                <p className="mt-2 text-sm text-muted">{meta.description}</p>
              </Link>
            );
          })}
        </div>
      </section>

      <section
        aria-labelledby="profile-heading"
        className="rounded-xl border border-border bg-card p-6"
      >
        <h2 id="profile-heading" className="text-lg font-semibold">
          Your profile and session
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
