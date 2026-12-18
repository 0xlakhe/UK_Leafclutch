import type { components } from "@/lib/api/schema";
import { COLLECTION_MODEL } from "./collection-model.generated";

export type DashboardSummary = components["schemas"]["DashboardSummary"];
export type DashboardReviewQueueItem =
  components["schemas"]["DashboardReviewQueueItem"];
export type DashboardExpiringApproval =
  components["schemas"]["DashboardExpiringApproval"];
export type DashboardCollection = DashboardReviewQueueItem["collection"];

export type DashboardSectionRow = {
  id: string;
  label: string;
  href: string;
  total: number;
  to_review: number;
};

const SECTION_GROUPS = COLLECTION_MODEL.dashboard_groups;

const PAGE_SECTION_LABELS: Record<string, string> =
  COLLECTION_MODEL.page_section_labels;

const PROOF_KIND_LABELS: Record<string, string> =
  COLLECTION_MODEL.proof_kind_labels;

const REVIEW_SECTION_LABELS: Record<DashboardCollection, string> =
  COLLECTION_MODEL.review_labels;

export function dashboardSections(
  content: DashboardSummary["content"],
): DashboardSectionRow[] {
  const counts = new Map(
    content.by_collection.map((row) => [row.collection, row]),
  );

  return SECTION_GROUPS.map((group) => ({
    id: group.id,
    label: group.label,
    href: `/admin/content/${group.primaryCollection}`,
    total: group.collections.reduce(
      (total, collection) => total + (counts.get(collection)?.total ?? 0),
      0,
    ),
    to_review: group.collections.reduce(
      (total, collection) =>
        total + (counts.get(collection)?.to_review ?? 0),
      0,
    ),
  }));
}

export function dashboardReviewTitle(
  item: Pick<DashboardReviewQueueItem, "collection" | "title">,
): string {
  if (item.collection === "page-sections") {
    return PAGE_SECTION_LABELS[item.title] ?? item.title;
  }

  if (item.collection === "proof-items") {
    return PROOF_KIND_LABELS[item.title] ?? item.title;
  }

  return item.title;
}

export function dashboardReviewSection(
  item: Pick<DashboardReviewQueueItem, "collection">,
): string {
  return REVIEW_SECTION_LABELS[item.collection];
}

export function dashboardReviewItemHref(
  item: Pick<DashboardReviewQueueItem, "collection" | "id">,
): string {
  return `/admin/content/${item.collection}/${item.id}`;
}

export function dashboardApprovalHref(
  approval: Pick<DashboardExpiringApproval, "record_kind" | "record_id">,
): string {
  const collection =
    COLLECTION_MODEL.approval_record_collections[approval.record_kind];
  return `/admin/content/${collection}/${encodeURIComponent(approval.record_id)}`;
}

export function dashboardApprovalTitle(
  approval: Pick<DashboardExpiringApproval, "record_kind" | "record_title">,
): string {
  if (approval.record_kind === "Proof approval") {
    return PROOF_KIND_LABELS[approval.record_title] ?? approval.record_title;
  }

  return approval.record_title;
}
