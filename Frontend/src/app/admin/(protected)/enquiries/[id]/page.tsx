import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { EnquiryDetailView } from "@/components/admin/enquiry-detail-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import { isUuid } from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import type { SearchParamsInput } from "@/lib/admin/query";
import { canOpenSection } from "@/lib/admin/sections";
import { loadEnquiryDetail } from "@/lib/admin/service-data";
import {
  addEnquiryNoteAction,
  deleteEnquiryAction,
  updateEnquiryAction,
} from "../actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Enquiry",
  robots: { index: false, follow: false },
};

type PageProps = {
  params: Promise<{ id: string }>;
  searchParams: Promise<SearchParamsInput>;
};

export default async function EnquiryDetailPage({
  params,
  searchParams,
}: PageProps) {
  const { id } = await params;

  if (!isUuid(id)) {
    notFound();
  }

  const search = await searchParams;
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
        backHref="/admin/enquiries"
        backLabel="Back to enquiries"
        retryHref={`/admin/enquiries/${id}`}
      />
    );
  }

  if (!canOpenSection(access.profile.role, "enquiries")) {
    return <AdminForbidden section="enquiries" />;
  }

  const detail = await loadEnquiryDetail(access.client, id);

  if (!detail.ok) {
    const issue = issueFromError(detail.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin/enquiries"
        backLabel="Back to enquiries"
        retryHref={`/admin/enquiries/${id}`}
      />
    );
  }

  return (
    <EnquiryDetailView
      enquiry={detail.data}
      notice={notice}
      updateAction={updateEnquiryAction.bind(null, id)}
      noteAction={addEnquiryNoteAction.bind(null, id)}
      deleteAction={deleteEnquiryAction.bind(null, id)}
    />
  );
}
