import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { ContentListView } from "@/components/admin/content-list-view";
import { getAdminAccess } from "@/lib/admin/access";
import {
  canRole,
  collectionMeta,
  isCollection,
} from "@/lib/admin/collections";
import {
  loadCategoryOptions,
  loadContentList,
  loadOrderItems,
} from "@/lib/admin/data";
import { issueFromError } from "@/lib/admin/issue";
import {
  parseContentListQuery,
  type SearchParamsInput,
} from "@/lib/admin/query";
import { noticeMessage } from "@/lib/admin/action-state";
import {
  createContentAction,
  reorderContentAction,
} from "../actions";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Content",
  robots: { index: false, follow: false },
};

type PageProps = {
  params: Promise<{ collection: string }>;
  searchParams: Promise<SearchParamsInput>;
};

export default async function ContentListPage({
  params,
  searchParams,
}: PageProps) {
  const { collection } = await params;

  if (!isCollection(collection)) {
    notFound();
  }

  const meta = collectionMeta(collection);
  const search = await searchParams;
  const query = parseContentListQuery(search, meta);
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
        retryHref={`/admin/content/${collection}`}
      />
    );
  }

  const list = await loadContentList(access.client, collection, query);

  if (!list.ok) {
    const issue = issueFromError(list.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        retryHref={`/admin/content/${collection}`}
      />
    );
  }

  const categoryOptions = meta.categoryField
    ? ((await loadCategoryOptions(access.client)) ?? [])
    : [];
  const canOrder =
    !meta.fixed && meta.ordered && canRole(access.profile.role, "order");
  const orderItems = canOrder
    ? await loadOrderItems(access.client, collection)
    : null;
  const orderIssue =
    canOrder && orderItems === null
      ? {
          kind: "unavailable" as const,
          code: "dependency_unavailable",
          message:
            "The complete order list could not be loaded. Retry before changing positions.",
        }
      : null;

  return (
    <ContentListView
      collection={collection}
      role={access.profile.role}
      items={list.data.items}
      nextCursor={list.data.next_cursor}
      query={query}
      categoryOptions={categoryOptions}
      orderItems={orderItems}
      orderIssue={orderIssue}
      createAction={createContentAction.bind(null, collection)}
      reorderAction={reorderContentAction.bind(null, collection)}
      notice={notice}
    />
  );
}
