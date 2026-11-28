import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { PreviewView } from "@/components/admin/preview-view";
import { getAdminAccess } from "@/lib/admin/access";
import { isCollection } from "@/lib/admin/collections";
import { loadPreviewItem } from "@/lib/admin/data";
import { issueFromError } from "@/lib/admin/issue";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Staff preview",
  robots: { index: false, follow: false },
};

type PageProps = {
  params: Promise<{ collection: string; id: string }>;
};

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

export default async function PreviewPage({ params }: PageProps) {
  const { collection, id } = await params;

  if (!isCollection(collection) || !isUuid(id)) {
    notFound();
  }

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
        backHref={`/admin/content/${collection}/${id}`}
        backLabel="Back to the editor"
        retryHref={`/admin/preview/${collection}/${id}`}
      />
    );
  }

  const preview = await loadPreviewItem(access.client, collection, id);

  if (!preview.ok) {
    const issue = issueFromError(preview.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        title={issue.kind === "not_found" ? "Preview not found" : undefined}
        backHref={`/admin/content/${collection}/${id}`}
        backLabel="Back to the editor"
        retryHref={`/admin/preview/${collection}/${id}`}
      />
    );
  }

  return <PreviewView collection={collection} item={preview.data} />;
}
