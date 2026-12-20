import type { components } from "@/lib/api/schema";

import { COLLECTION_MODEL } from "./collection-model.generated";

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

export const COLLECTION_ORDER: readonly Collection[] =
  COLLECTION_MODEL.collection_order;

export const COLLECTIONS: Readonly<Record<Collection, CollectionMeta>> =
  Object.fromEntries(
    COLLECTION_MODEL.collections.map((entry) => [entry.collection, entry]),
  ) as Record<Collection, CollectionMeta>;

export const CONTENT_FILTER_STATUSES = [
  "draft",
  "in_review",
  "published",
  "unpublished",
] as const;

export type ContentFilterStatus = (typeof CONTENT_FILTER_STATUSES)[number];

export const PROOF_KINDS = COLLECTION_MODEL.proof_kinds;
export type ProofKind = (typeof PROOF_KINDS)[number];

export const LEGAL_KEYS = COLLECTION_MODEL.legal_keys;

export const PAGE_SECTION_KEYS = COLLECTION_MODEL.page_section_keys;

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

export function canEditCollection(role: UserRole): boolean {
  return canRole(role, "edit");
}

export type ContentDeleteEligibility = {
  canDelete: boolean;
  refusal: string | null;
};

const FIXED_DELETE_REFUSAL = "Fixed collections cannot be deleted.";
const PUBLISHED_DELETE_REFUSAL =
  "Unpublish this item before deleting it. The API returns 409 invalid_state while a published pointer exists.";
const IN_REVIEW_DELETE_REFUSAL =
  "This draft is in review. Save a draft change to return it to draft before deleting it; the API returns 409 invalid_state while it is in review.";
const OTHER_OWNER_DELETE_REFUSAL =
  "Only the Editor who created this draft, or an Admin, can delete it. The API returns 403 forbidden.";
const NULL_CREATOR_DELETE_REFUSAL =
  "This item has no recorded creator. Only an Admin can delete it; the API returns 403 forbidden.";

export function contentDeleteEligibility(
  role: UserRole,
  item: Pick<
    ContentItemSummary,
    "created_by" | "draft_state" | "published_version_id"
  >,
  profileId: string,
  meta: Pick<CollectionMeta, "fixed" | "deleteRefusal">,
): ContentDeleteEligibility {
  if (meta.fixed) {
    return {
      canDelete: false,
      refusal: meta.deleteRefusal ?? FIXED_DELETE_REFUSAL,
    };
  }

  if (item.published_version_id != null) {
    return { canDelete: false, refusal: PUBLISHED_DELETE_REFUSAL };
  }

  if (role === "Admin") {
    return { canDelete: true, refusal: null };
  }

  if (item.draft_state !== "draft") {
    return { canDelete: false, refusal: IN_REVIEW_DELETE_REFUSAL };
  }

  if (!item.created_by) {
    return { canDelete: false, refusal: NULL_CREATOR_DELETE_REFUSAL };
  }

  if (item.created_by.id !== profileId) {
    return { canDelete: false, refusal: OTHER_OWNER_DELETE_REFUSAL };
  }

  return { canDelete: true, refusal: null };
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
