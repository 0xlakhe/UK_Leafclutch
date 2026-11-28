import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { ContentEditorView } from "@/components/admin/content-editor-view";
import { getAdminAccess } from "@/lib/admin/access";
import { collectionMeta, isCollection } from "@/lib/admin/collections";
import {
  loadCategoryOptions,
  loadContentDetail,
  loadVersion,
  loadVersions,
} from "@/lib/admin/data";
import { issueFromError } from "@/lib/admin/issue";
import { noticeMessage } from "@/lib/admin/action-state";
import type { SearchParamsInput } from "@/lib/admin/query";
import {
  approveLegalContentAction,
  approveProductContentAction,
  deleteContentAction,
  publishContentAction,
  rollbackContentAction,
  saveDraftAction,
  submitContentAction,
  unpublishContentAction,
} from "../../actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Edit content",
  robots: { index: false, follow: false },
};

type PageProps = {
  params: Promise<{ collection: string; id: string }>;
  searchParams: Promise<SearchParamsInput>;
};

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

export default async function ContentEditorPage({
  params,
  searchParams,
}: PageProps) {
  const { collection, id } = await params;

  if (!isCollection(collection) || !isUuid(id)) {
    notFound();
  }

  const meta = collectionMeta(collection);
  const search = await searchParams;
  const tab = search.tab === "published" ? "published" : "draft";
  const versionParam =
    typeof search.version === "string" && isUuid(search.version)
      ? search.version
      : null;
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
        retryHref={`/admin/content/${collection}/${id}`}
      />
    );
  }

  const [detail, versions, categoryOptions] = await Promise.all([
    loadContentDetail(access.client, collection, id),
    loadVersions(access.client, collection, id),
    meta.categoryField ? loadCategoryOptions(access.client) : Promise.resolve(null),
  ]);

  if (!detail.ok) {
    const issue = issueFromError(detail.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref={`/admin/content/${collection}`}
        backLabel={`Back to ${meta.label.toLowerCase()}`}
        retryHref={`/admin/content/${collection}/${id}`}
      />
    );
  }

  const versionsIssue = versions.ok ? null : issueFromError(versions.error);

  if (versionsIssue?.redirectTo) {
    redirect(versionsIssue.redirectTo);
  }

  const versionResult = versionParam
    ? await loadVersion(access.client, collection, id, versionParam)
    : null;
  const versionIssue =
    versionResult && !versionResult.ok
      ? issueFromError(versionResult.error)
      : null;

  if (versionIssue?.redirectTo) {
    redirect(versionIssue.redirectTo);
  }

  return (
    <ContentEditorView
      collection={collection}
      role={access.profile.role}
      profileId={access.profile.id}
      item={detail.data}
      versions={versions.ok ? versions.data.items : []}
      versionsIssue={versionsIssue}
      versionDetail={versionResult?.ok ? versionResult.data : null}
      versionIssue={versionIssue}
      tab={tab}
      categoryOptions={categoryOptions ?? []}
      saveAction={saveDraftAction.bind(null, collection, id)}
      submitAction={submitContentAction.bind(null, collection, id)}
      publishAction={publishContentAction.bind(null, collection, id)}
      unpublishAction={unpublishContentAction.bind(null, collection, id)}
      rollbackAction={rollbackContentAction.bind(null, collection, id)}
      deleteAction={deleteContentAction.bind(null, collection, id)}
      approveLegalAction={approveLegalContentAction.bind(null, collection, id)}
      approveProductAction={approveProductContentAction.bind(null, collection, id)}
      notice={notice}
    />
  );
}
