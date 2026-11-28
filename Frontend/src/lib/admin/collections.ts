import type { components } from "@/lib/api/schema";

export type Collection = components["schemas"]["Collection"];
export type UserRole = components["schemas"]["UserRole"];
export type ContentItemSummary = components["schemas"]["ContentItemSummary"];
export type ContentItemDetail = components["schemas"]["ContentItemDetail"];
export type ContentVersion = components["schemas"]["ContentVersion"];
export type ContentVersionSummary =
  components["schemas"]["ContentVersionSummary"];
export type CollectionData = components["schemas"]["CollectionData"];

export type ContentOrderOption = {
  id: string;
  label: string;
};

export type ApprovalKind = "client" | "legal" | "product";

export type CollectionMeta = {
  collection: Collection;
  label: string;
  description: string;
  /** Fixed collections cannot be created, deleted or reordered. */
  fixed: boolean;
  ordered: boolean;
  /** Editor/Admin can draft; site settings is Admin-only in the design. */
  adminOnlyEditing: boolean;
  approval: ApprovalKind | null;
  /** Payload field that names a service category, where the collection has one. */
  categoryField: "category_id" | "service_category_id" | null;
  /** Proof items carry a fixed kind on the identity. */
  identityKind: boolean;
  identityLabel: string;
  fixedReason: string | null;
  createRefusal: string | null;
  deleteRefusal: string | null;
  orderRefusal: string | null;
};

const FIXED_REASON =
  "Fixed records are seeded. Create is refused with 422 validation_error; delete and reorder with 409 invalid_state.";

export const COLLECTIONS: Readonly<Record<Collection, CollectionMeta>> = {
  "page-sections": {
    collection: "page-sections",
    label: "Page sections",
    description:
      "The ten landing-page sections, edited by fixed key and published in a fixed order.",
    fixed: true,
    ordered: false,
    adminOnlyEditing: false,
    approval: null,
    categoryField: null,
    identityKind: false,
    identityLabel: "Section key",
    fixedReason: FIXED_REASON,
    createRefusal:
      "Page sections cannot be created; the ten section keys are seeded.",
    deleteRefusal: "Page sections cannot be deleted; the API returns 409 invalid_state.",
    orderRefusal:
      "Page sections use a fixed position. Reorder is refused with 409 invalid_state.",
  },
  services: {
    collection: "services",
    label: "Services",
    description:
      "Service entries grouped by category. A service can only publish while its category is published.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: null,
    categoryField: "category_id",
    identityKind: false,
    identityLabel: "Slug",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  "service-categories": {
    collection: "service-categories",
    label: "Service categories",
    description:
      "Categories that group services. A category in use cannot be unpublished or deleted.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: null,
    categoryField: null,
    identityKind: false,
    identityLabel: "Slug",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  projects: {
    collection: "projects",
    label: "Projects",
    description:
      "Featured work. Publishing or rolling back needs an active client approval for the chosen version.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: "client",
    categoryField: "service_category_id",
    identityKind: false,
    identityLabel: "Slug",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  "proof-items": {
    collection: "proof-items",
    label: "Proof items",
    description:
      "Figures, testimonials and logos. Publishing needs an active client approval for the chosen version.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: "client",
    categoryField: null,
    identityKind: true,
    identityLabel: "Kind",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  faqs: {
    collection: "faqs",
    label: "FAQs",
    description: "Frequently asked questions, published in the order set below.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: null,
    categoryField: null,
    identityKind: false,
    identityLabel: "Question",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  "legal-pages": {
    collection: "legal-pages",
    label: "Legal pages",
    description:
      "Privacy, cookies, terms and accessibility. Each version needs approval by a different Admin.",
    fixed: true,
    ordered: false,
    adminOnlyEditing: false,
    approval: "legal",
    categoryField: null,
    identityKind: false,
    identityLabel: "Legal key",
    fixedReason: FIXED_REASON,
    createRefusal:
      "Legal pages cannot be created; the four legal keys are seeded.",
    deleteRefusal: "Legal pages cannot be deleted; the API returns 409 invalid_state.",
    orderRefusal:
      "Legal pages are not an ordered collection. Reorder is refused with 409 invalid_state.",
  },
  products: {
    collection: "products",
    label: "Products",
    description:
      "Placeholder-only under the closed D-3 decision. Publishing needs UK approval on the chosen version; there is no public product route yet.",
    fixed: false,
    ordered: true,
    adminOnlyEditing: false,
    approval: "product",
    categoryField: null,
    identityKind: false,
    identityLabel: "Slug",
    fixedReason: null,
    createRefusal: null,
    deleteRefusal: null,
    orderRefusal: null,
  },
  "site-settings": {
    collection: "site-settings",
    label: "Site settings",
    description:
      "The single site-settings record: company details, working hours, footer links and SEO defaults.",
    fixed: true,
    ordered: false,
    adminOnlyEditing: true,
    approval: null,
    categoryField: null,
    identityKind: false,
    identityLabel: "Settings key",
    fixedReason: FIXED_REASON,
    createRefusal: "Site settings is a singleton; it cannot be created again.",
    deleteRefusal: "Site settings cannot be deleted; the API returns 409 invalid_state.",
    orderRefusal:
      "Site settings is a singleton and is not ordered. Reorder is refused with 409 invalid_state.",
  },
};

export const COLLECTION_ORDER: readonly Collection[] = [
  "page-sections",
  "services",
  "service-categories",
  "projects",
  "proof-items",
  "faqs",
  "legal-pages",
  "products",
  "site-settings",
];

export const CONTENT_FILTER_STATUSES = [
  "draft",
  "in_review",
  "published",
  "unpublished",
] as const;

export type ContentFilterStatus = (typeof CONTENT_FILTER_STATUSES)[number];

export const PROOF_KINDS = ["figure", "testimonial", "logo"] as const;
export type ProofKind = (typeof PROOF_KINDS)[number];

export const LEGAL_KEYS = [
  "privacy",
  "cookies",
  "terms",
  "accessibility",
] as const;

export const PAGE_SECTION_KEYS = [
  "hero",
  "proof_figures",
  "services",
  "not_sure",
  "featured_work",
  "how_we_work",
  "about",
  "testimonials",
  "faqs",
  "contact",
] as const;

export function isCollection(value: string): value is Collection {
  return (COLLECTION_ORDER as readonly string[]).includes(value);
}

export function collectionMeta(collection: Collection): CollectionMeta {
  return COLLECTIONS[collection];
}

export function isContentFilterStatus(
  value: string,
): value is ContentFilterStatus {
  return (CONTENT_FILTER_STATUSES as readonly string[]).includes(value);
}

export function isProofKind(value: string): value is ProofKind {
  return (PROOF_KINDS as readonly string[]).includes(value);
}

export function canRole(
  role: UserRole,
  capability: "create" | "edit" | "publish" | "approve" | "delete" | "order",
): boolean {
  if (capability === "create" || capability === "edit") {
    return role === "Admin" || role === "Editor";
  }

  return role === "Admin";
}

export function canEditCollection(
  role: UserRole,
  meta: CollectionMeta,
): boolean {
  return canRole(role, "edit") && (!meta.adminOnlyEditing || role === "Admin");
}

export function identityLabel(
  item: Pick<ContentItemSummary, "key" | "slug" | "kind" | "id">,
): string {
  return item.key ?? item.slug ?? item.kind ?? item.id;
}

export function statusLabel(status: ContentItemSummary["draft_state"]): string {
  return status === "in_review" ? "In review" : "Draft";
}

export function approvalLabel(
  approval: ContentItemSummary["approval"],
): string {
  if (!approval) {
    return "No client approval";
  }

  if (!approval.active) {
    return approval.revoked_at ? "Approval revoked" : "Approval expired";
  }

  return approval.expires_on
    ? `Approved until ${approval.expires_on}`
    : "Approved";
}
