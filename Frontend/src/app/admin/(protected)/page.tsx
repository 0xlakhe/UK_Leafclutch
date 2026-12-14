import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { DashboardView } from "@/components/admin/dashboard-view";
import { getAdminAccess } from "@/lib/admin/access";
import { issueFromError } from "@/lib/admin/issue";
import { loadDashboard } from "@/lib/admin/service-data";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Today",
  robots: { index: false, follow: false },
};

export default async function AdminHomePage() {
  const access = await getAdminAccess();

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
        backLabel="Back to dashboard"
        retryHref="/admin"
      />
    );
  }

  const { profile, session } = access;
  const result = await loadDashboard(access.client);

  if (!result.ok) {
    const issue = issueFromError(result.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin"
      />
    );
  }

  return (
    <DashboardView data={result.data} profile={profile} session={session} />
  );
}
