import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { MediaDetailView } from "@/components/admin/media-detail-view";
import { getAdminAccess } from "@/lib/admin/access";
import { noticeMessage } from "@/lib/admin/action-state";
import { isUuid } from "@/lib/admin/filters";
import { issueFromError } from "@/lib/admin/issue";
import { loadMediaDetail, loadMediaPreview } from "@/lib/admin/service-data";
import type { SearchParamsInput } from "@/lib/admin/query";
import { deleteMediaAction, updateMediaAction } from "../actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Media item",
  robots: { index: false, follow: false },
};

type PageProps = {
  params: Promise<{ id: string }>;
  searchParams: Promise<SearchParamsInput>;
};

export default async function MediaDetailPage({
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
        backHref="/admin/media"
        backLabel="Back to media"
        retryHref={`/admin/media/${id}`}
      />
    );
  }

  const media = await loadMediaDetail(access.client, id);

  if (!media.ok) {
    const issue = issueFromError(media.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin/media"
        backLabel="Back to media"
        retryHref={`/admin/media/${id}`}
      />
    );
  }

  const preview = await loadMediaPreview(access.client, id);
  let previewUrl: string | null = null;
  let previewExpiresAt: string | null = null;
  let previewError: string | null = null;

  if (preview.ok) {
    previewUrl = preview.data.url;
    previewExpiresAt = preview.data.expires_at;
  } else {
    const issue = issueFromError(preview.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    previewError = issue.requestId
      ? `${issue.message} (request id ${issue.requestId})`
      : issue.message;
  }

  return (
    <MediaDetailView
      media={media.data}
      role={access.profile.role}
      profileId={access.profile.id}
      previewUrl={previewUrl}
      previewExpiresAt={previewExpiresAt}
      previewError={previewError}
      notice={notice}
      updateAction={updateMediaAction.bind(null, id)}
      deleteAction={deleteMediaAction.bind(null, id)}
    />
  );
}
