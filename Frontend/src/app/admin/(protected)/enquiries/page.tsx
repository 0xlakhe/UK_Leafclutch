import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { EnquiriesListView } from "@/components/admin/enquiries-list-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import {
  dateRangeError,
  parseEnquiryListQuery,
} from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import type { SearchParamsInput } from "@/lib/admin/query";
import { canOpenSection } from "@/lib/admin/sections";
import { loadEnquiryList } from "@/lib/admin/service-data";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Enquiries",
  robots: { index: false, follow: false },
};

type PageProps = { searchParams: Promise<SearchParamsInput> };

export default async function EnquiriesPage({ searchParams }: PageProps) {
  const search = await searchParams;
  const query = parseEnquiryListQuery(search);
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
        retryHref="/admin/enquiries"
      />
    );
  }

  if (!canOpenSection(access.profile.role, "enquiries")) {
    return <AdminForbidden section="enquiries" />;
  }

  const range = dateRangeError(query.from, query.to);

  if (range) {
    return (
      <EnquiriesListView
        items={[]}
        nextCursor={null}
        query={query}
        notice={notice}
        filterError={range.message}
      />
    );
  }

  const list = await loadEnquiryList(access.client, query);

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
        retryHref="/admin/enquiries"
      />
    );
  }

  return (
    <EnquiriesListView
      items={list.data.items}
      nextCursor={list.data.next_cursor}
      query={query}
      notice={notice}
    />
  );
}
