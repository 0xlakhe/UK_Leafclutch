import type { components } from "@/lib/api/schema";

export const ITEM_ID = "01234567-89ab-7cde-8f01-23456789abcd";
export const VERSION_ID = "11234567-89ab-7cde-8f01-23456789abcd";
export const OLD_VERSION_ID = "21234567-89ab-7cde-8f01-23456789abcd";
export const CATEGORY_ID = "31234567-89ab-7cde-8f01-23456789abcd";
export const MEDIA_ID = "41234567-89ab-7cde-8f01-23456789abcd";

export const TEST_ADMIN: components["schemas"]["User"] = {
  id: "51234567-89ab-7cde-8f01-23456789abcd",
  name: "Alex Admin",
  email: "admin@example.org",
  role: "Admin",
  mfa_enrolled_at: "2026-11-01T10:00:00Z",
  last_sign_in_at: "2026-11-28T09:00:00Z",
  last_seen_at: "2026-11-28T09:00:00Z",
};

export const TEST_EDITOR: components["schemas"]["User"] = {
  ...TEST_ADMIN,
  id: "61234567-89ab-7cde-8f01-23456789abcd",
  name: "Eve Editor",
  email: "editor@example.org",
  role: "Editor",
};

export const TEST_OTHER_ADMIN: components["schemas"]["UserSummary"] = {
  id: "71234567-89ab-7cde-8f01-23456789abcd",
  name: "Other Admin",
};

export function version(
  overrides: Partial<components["schemas"]["ContentVersion"]> = {},
): components["schemas"]["ContentVersion"] {
  return {
    id: VERSION_ID,
    version_number: 3,
    created_at: "2026-11-28T10:00:00Z",
    created_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name },
    data: {
      collection: "services",
      category_id: CATEGORY_ID,
      title: "Example service",
      short_description: "A short description.",
    },
    ...overrides,
  };
}

export function versionSummary(
  overrides: Partial<components["schemas"]["ContentVersionSummary"]> = {},
): components["schemas"]["ContentVersionSummary"] {
  return {
    id: VERSION_ID,
    version_number: 3,
    created_at: "2026-11-28T10:00:00Z",
    created_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name },
    ...overrides,
  };
}

export function itemSummary(
  overrides: Partial<components["schemas"]["ContentItemSummary"]> = {},
): components["schemas"]["ContentItemSummary"] {
  return {
    id: ITEM_ID,
    collection: "services",
    slug: "example-service",
    key: null,
    kind: null,
    draft_state: "draft",
    draft_version_id: VERSION_ID,
    published_version_id: null,
    approval: null,
    updated_at: "2026-11-28T10:00:00Z",
    updated_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name },
    ...overrides,
  };
}

export function itemDetail(
  overrides: Partial<components["schemas"]["ContentItemDetail"]> = {},
): components["schemas"]["ContentItemDetail"] {
  return {
    ...itemSummary(),
    draft: version(),
    published: null,
    ...overrides,
  };
}

export const APPROVAL_ID = "81234567-89ab-7cde-8f01-23456789abcd";
export const ENQUIRY_ID = "91234567-89ab-7cde-8f01-23456789abcd";
export const INVITE_ID = "a1234567-89ab-7cde-8f01-23456789abcd";
export const STAFF_ID = "b1234567-89ab-7cde-8f01-23456789abcd";

export function mediaItem(
  overrides: Partial<components["schemas"]["Media"]> = {},
): components["schemas"]["Media"] {
  return {
    id: MEDIA_ID,
    bucket: "media-public",
    object_key: "abc123.png",
    original_filename: "team.png",
    mime_type: "image/png",
    byte_size: 2048,
    width: 1200,
    height: 800,
    checksum: "a".repeat(64),
    alt_text: "Team at a desk",
    visibility: "public",
    uploader: TEST_OTHER_ADMIN,
    created_at: "2026-11-28T10:00:00Z",
    deleted_at: null,
    ...overrides,
  };
}

export function approval(
  overrides: Partial<components["schemas"]["Approval"]> = {},
): components["schemas"]["Approval"] {
  return {
    id: APPROVAL_ID,
    project_version_id: VERSION_ID,
    proof_item_version_id: null,
    approved_by: "Jordan Client",
    approved_on: "2026-11-01",
    expires_on: "2027-05-01",
    revoked_at: null,
    evidence_media_id: MEDIA_ID,
    active: true,
    created_at: "2026-11-01T10:00:00Z",
    ...overrides,
  };
}

export function enquiryDetail(
  overrides: Partial<components["schemas"]["EnquiryDetail"]> = {},
): components["schemas"]["EnquiryDetail"] {
  return {
    id: ENQUIRY_ID,
    name: "Sam Example",
    email: "sam@example.org",
    company: "Example Ltd",
    service_id: null,
    service_label: "Website build",
    message: "We would like a quote for a new site.",
    source_page: "/",
    consent_notice_version_label: "Privacy notice v3",
    status: "New",
    first_replied_at: null,
    created_at: "2026-11-28T09:00:00Z",
    notes: [],
    ...overrides,
  };
}

export function staffUser(
  overrides: Partial<components["schemas"]["AdminUser"]> = {},
): components["schemas"]["AdminUser"] {
  return {
    id: STAFF_ID,
    name: "Sam Staff",
    email: "sam.staff@example.org",
    role: "Editor",
    mfa_enrolled_at: "2026-11-01T10:00:00Z",
    last_sign_in_at: "2026-11-28T09:00:00Z",
    last_seen_at: "2026-11-28T09:00:00Z",
    disabled_at: null,
    created_at: "2026-10-01T10:00:00Z",
    updated_at: "2026-11-28T09:00:00Z",
    ...overrides,
  };
}

export function adminInvite(
  overrides: Partial<components["schemas"]["AdminInvite"]> = {},
): components["schemas"]["AdminInvite"] {
  return {
    id: INVITE_ID,
    email: "new.staff@example.org",
    name: "New Staff",
    role: "Editor",
    expires_at: "2026-12-05T10:00:00Z",
    created_at: "2026-11-28T10:00:00Z",
    invited_by: TEST_OTHER_ADMIN,
    ...overrides,
  };
}

export function auditEntry(
  overrides: Partial<components["schemas"]["AuditEntry"]> = {},
): components["schemas"]["AuditEntry"] {
  return {
    id: "c1234567-89ab-7cde-8f01-23456789abcd",
    actor: TEST_OTHER_ADMIN,
    action: "enquiry.status",
    entity_type: "enquiry",
    entity_id: ENQUIRY_ID,
    summary: "Enquiry status updated.",
    changes: { status: "In progress" },
    created_at: "2026-11-28T10:00:00Z",
    ...overrides,
  };
}
