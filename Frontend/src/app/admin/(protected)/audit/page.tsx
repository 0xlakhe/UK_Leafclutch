import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { getCurrentAdmin } from "@/lib/auth/current-admin";

export const metadata: Metadata = {
  title: "Audit",
  robots: { index: false, follow: false },
};

export default async function AuditPage() {
  const access = await getCurrentAdmin();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <AdminIssuePanel
        issue={{
          kind: "unavailable",
          code: "unavailable",
          message: access.message,
          requestId: access.requestId,
        }}
        backHref="/admin"
        backLabel="Back to the dashboard"
      />
    );
  }

  if (access.profile.role !== "Admin") {
    return (
      <AdminIssuePanel
        issue={{
          kind: "forbidden",
          code: "forbidden",
          message:
            "The audit log is Admin-only. The API returns 403 for an Editor.",
        }}
        title="Audit is Admin-only"
        backHref="/admin"
        backLabel="Back to the dashboard"
      />
    );
  }

  return (
    <main className="space-y-6">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Leafclutch UK admin
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">Audit</h1>
        <p className="max-w-2xl text-muted">
          The append-only audit log, filters and retention window arrive in F5.
        </p>
      </header>
      <p className="rounded-xl border border-border bg-card p-6 text-sm text-muted">
        Audit rows never contain editorial copy, enquiry contents, tokens or
        passwords. Filtered sensitive values are never rendered.
      </p>
    </main>
  );
}
