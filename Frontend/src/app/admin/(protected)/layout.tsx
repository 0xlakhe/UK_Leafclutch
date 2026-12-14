import Link from "next/link";
import { redirect } from "next/navigation";

import { AdminNav } from "@/components/admin/admin-nav";
import { SubmitButton } from "@/components/submit-button";
import { getCurrentAdmin } from "@/lib/auth/current-admin";
import { signOutAction } from "./actions";

export const dynamic = "force-dynamic";

function Unavailable({
  message,
  requestId,
}: {
  message: string;
  requestId?: string;
}) {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl flex-col justify-center gap-4 px-6 py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Admin panel</h1>
      <p role="alert" className="rounded-md border border-border bg-card p-4 text-sm">
        {message}
      </p>
      {requestId ? (
        <p className="text-xs text-muted">
          Request id: <span className="font-mono break-all">{requestId}</span>
        </p>
      ) : null}
    </main>
  );
}

export default async function ProtectedAdminLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const access = await getCurrentAdmin();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <Unavailable message={access.message} requestId={access.requestId} />
    );
  }

  const { profile, session } = access;

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div>
            <Link
              href="/admin"
              className="text-sm font-medium uppercase tracking-[0.18em] text-muted focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              Leafclutch UK admin
            </Link>
            <p className="mt-1 text-sm">
              {profile.name} <span className="text-muted">·</span>{" "}
              <span className="font-medium">{profile.role}</span>{" "}
              <span className="text-muted">·</span>{" "}
              <span className="font-mono text-xs">{session.aal}</span>
            </p>
          </div>
          <form action={signOutAction}>
            <SubmitButton pendingLabel="Signing out…">Sign out</SubmitButton>
          </form>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[16rem_minmax(0,1fr)] lg:py-10">
        <aside aria-label="Admin navigation" className="lg:sticky lg:top-6 lg:self-start">
          <div className="rounded-xl border border-border bg-card p-2">
            <AdminNav role={profile.role} />
          </div>
          <p className="mt-3 px-2 text-xs text-muted">
            Hidden controls are not a security boundary. FastAPI checks the role
            and aal2 on every request.
          </p>
        </aside>
        <div className="min-w-0">{children}</div>
      </div>
    </div>
  );
}
