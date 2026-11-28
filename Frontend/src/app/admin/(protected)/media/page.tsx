import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { MediaLibraryView } from "@/components/admin/media-library-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import { parseMediaListQuery } from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import { loadMediaList } from "@/lib/admin/service-data";
import type { SearchParamsInput } from "@/lib/admin/query";
import { completeMediaUploadAction, presignMediaUploadAction } from "./actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Media",
  robots: { index: false, follow: false },
};

type PageProps = { searchParams: Promise<SearchParamsInput> };

export default async function MediaPage({ searchParams }: PageProps) {
  const search = await searchParams;
  const query = parseMediaListQuery(search);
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
        retryHref="/admin/media"
      />
    );
  }

  const list = await loadMediaList(access.client, query);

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
        retryHref="/admin/media"
      />
    );
  }

  return (
    <MediaLibraryView
      role={access.profile.role}
      items={list.data.items}
      nextCursor={list.data.next_cursor}
      query={query}
      notice={notice}
      presignAction={presignMediaUploadAction}
      completeAction={completeMediaUploadAction}
    />
  );
}
