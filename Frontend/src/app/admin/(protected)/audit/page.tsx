import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { AuditView } from "@/components/admin/audit-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import {
  dateRangeError,
  parseAuditListQuery,
} from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import type { SearchParamsInput } from "@/lib/admin/query";
import { canOpenSection } from "@/lib/admin/sections";
import { loadAuditList } from "@/lib/admin/service-data";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Audit",
  robots: { index: false, follow: false },
};

type PageProps = { searchParams: Promise<SearchParamsInput> };

export default async function AuditPage({ searchParams }: PageProps) {
  const search = await searchParams;
  const query = parseAuditListQuery(search);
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
        retryHref="/admin/audit"
      />
    );
  }

  if (!canOpenSection(access.profile.role, "audit")) {
    return <AdminForbidden section="audit" />;
  }

  const range = dateRangeError(query.from, query.to);

  if (range) {
    return (
      <AuditView
        items={[]}
        nextCursor={null}
        query={query}
        notice={notice}
        filterError={range.message}
      />
    );
  }

  const list = await loadAuditList(access.client, query);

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
        retryHref="/admin/audit"
      />
    );
  }

  return (
    <AuditView
      items={list.data.items}
      nextCursor={list.data.next_cursor}
      query={query}
      notice={notice}
    />
  );
}
