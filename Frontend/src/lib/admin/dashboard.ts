import type { components } from "@/lib/api/schema";
import { collectionMeta, type Collection } from "./collections";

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

const SECTION_GROUPS: readonly {
  id: string;
  label: string;
  primaryCollection: Collection;
  collections: readonly DashboardCollection[];
}[] = [
  {
    id: "sections",
    label: collectionMeta("page-sections").label,
    primaryCollection: "page-sections",
    collections: ["page-sections"],
  },
  {
    id: "services",
    label: collectionMeta("services").label,
    primaryCollection: "services",
    collections: ["services", "service-categories"],
  },
  {
    id: "projects",
    label: collectionMeta("projects").label,
    primaryCollection: "projects",
    collections: ["projects"],
  },
  {
    id: "proof-items",
    label: collectionMeta("proof-items").label,
    primaryCollection: "proof-items",
    collections: ["proof-items"],
  },
  {
    id: "faqs",
    label: collectionMeta("faqs").label,
    primaryCollection: "faqs",
    collections: ["faqs"],
  },
  {
    id: "legal-pages",
    label: collectionMeta("legal-pages").label,
    primaryCollection: "legal-pages",
    collections: ["legal-pages"],
  },
];

const APPROVAL_COLLECTIONS: Record<
  DashboardExpiringApproval["record_kind"],
  Collection
> = {
  "Project approval": "projects",
  "Proof approval": "proof-items",
};

const PAGE_SECTION_LABELS: Record<string, string> = {
  hero: "Hero",
  proof_figures: "Proof figures",
  services: "Services",
  not_sure: "Not sure",
  featured_work: "Featured work",
  how_we_work: "How we work",
  about: "About",
  testimonials: "Testimonials",
  faqs: "FAQs",
  contact: "Contact",
};

const PROOF_KIND_LABELS: Record<string, string> = {
  figure: "Figure",
  testimonial: "Testimonial",
  logo: "Logo",
};

const REVIEW_SECTION_LABELS: Record<DashboardCollection, string> = {
  "page-sections": "Page section",
  services: "Service",
  "service-categories": "Service",
  projects: "Project",
  "proof-items": "Proof item",
  faqs: "FAQ",
  "legal-pages": "Legal page",
};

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
  const collection = APPROVAL_COLLECTIONS[approval.record_kind];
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
