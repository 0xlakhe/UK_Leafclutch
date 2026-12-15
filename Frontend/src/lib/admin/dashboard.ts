import type { components } from "@/lib/api/schema";
import type { Collection } from "./collections";

export type DashboardSummary = components["schemas"]["DashboardSummary"];
export type DashboardSectionRow =
  components["schemas"]["DashboardSectionRow"];
export type DashboardReviewQueueItem =
  components["schemas"]["DashboardReviewQueueItem"];
export type DashboardExpiringApproval =
  components["schemas"]["DashboardExpiringApproval"];

/**
 * The contract's section hrefs (`/sections`, `/projects`, …) are API paths, not
 * harness routes. Map the stable section id to its admin collection route.
 */
const SECTION_COLLECTIONS: Record<DashboardSectionRow["id"], Collection> = {
  sections: "page-sections",
  services: "services",
  projects: "projects",
  "proof-items": "proof-items",
  faqs: "faqs",
  "legal-pages": "legal-pages",
};

const APPROVAL_COLLECTIONS: Record<
  DashboardExpiringApproval["record_kind"],
  Collection
> = {
  "Project approval": "projects",
  "Proof approval": "proof-items",
};

export function dashboardSectionHref(id: DashboardSectionRow["id"]): string {
  return `/admin/content/${SECTION_COLLECTIONS[id]}`;
}

export function dashboardReviewItemHref(
  item: Pick<DashboardReviewQueueItem, "collection" | "id">,
): string {
  return `/admin/content/${item.collection}/${item.id}`;
}

function hrefRecordId(href: string): string | null {
  const path = href.split(/[?#]/, 1)[0] ?? "";
  const segments = path.split("/").filter(Boolean);
  return segments.length > 0 ? (segments[segments.length - 1] ?? null) : null;
}

export function dashboardApprovalHref(
  approval: Pick<DashboardExpiringApproval, "record_kind" | "href">,
): string {
  const id = hrefRecordId(approval.href);
  const collection = APPROVAL_COLLECTIONS[approval.record_kind];

  return id
    ? `/admin/content/${collection}/${encodeURIComponent(id)}`
    : "/admin/approvals";
}
