import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { ApprovalsView } from "@/components/admin/approvals-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import { parseApprovalListQuery } from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import type { SearchParamsInput } from "@/lib/admin/query";
import { canOpenSection } from "@/lib/admin/sections";
import { loadApprovalList, loadApprovalOptions } from "@/lib/admin/service-data";
import { recordApprovalAction, revokeApprovalAction } from "./actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Approvals",
  robots: { index: false, follow: false },
};

type PageProps = { searchParams: Promise<SearchParamsInput> };

export default async function ApprovalsPage({ searchParams }: PageProps) {
  const search = await searchParams;
  const query = parseApprovalListQuery(search);
  const notice = noticeMessage(
    typeof search.notice === "string" ? search.notice : undefined,
  );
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
        retryHref="/admin/approvals"
      />
    );
  }

  if (!canOpenSection(access.profile.role, "approvals")) {
    return <AdminForbidden section="approvals" />;
  }

  const [list, options] = await Promise.all([
    loadApprovalList(access.client, query),
    loadApprovalOptions(access.client),
  ]);

  if (!list.ok) {
    const issue = issueFromError(list.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin/approvals"
      />
    );
  }

  return (
    <ApprovalsView
      role={access.profile.role}
      items={list.data.items}
      nextCursor={list.data.next_cursor}
      query={query}
      options={options}
      notice={notice}
      recordAction={recordApprovalAction}
      revokeAction={revokeApprovalAction}
    />
  );
}
