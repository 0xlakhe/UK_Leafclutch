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

export function dashboardSummary(
  overrides: Partial<components["schemas"]["DashboardSummary"]> = {},
): components["schemas"]["DashboardSummary"] {
  return {
    generated_at: "2026-12-15T12:00:00Z",
    window_days: 30,
    content: {
      pipeline: {
        draft: 4,
        in_review: 2,
        unpublished_changes: 3,
        published: 9,
        total: 18,
      },
      by_section: [
        {
          id: "sections",
          label: "Page sections",
          section: "Page section",
          href: "/sections",
          total: 6,
          to_review: 2,
        },
        {
          id: "services",
          label: "Services",
          section: "Service",
          href: "/services",
          total: 3,
          to_review: 2,
        },
        {
          id: "projects",
          label: "Projects",
          section: "Project",
          href: "/projects",
          total: 2,
          to_review: 2,
        },
        {
          id: "proof-items",
          label: "Proof items",
          section: "Proof item",
          href: "/proof-items",
          total: 2,
          to_review: 1,
        },
        {
          id: "faqs",
          label: "FAQs",
          section: "FAQ",
          href: "/faqs",
          total: 3,
          to_review: 1,
        },
        {
          id: "legal-pages",
          label: "Legal pages",
          section: "Legal page",
          href: "/legal-pages",
          total: 2,
          to_review: 1,
        },
      ],
      review_queue: {
        total: 9,
        items: [
          {
            id: "d1234567-89ab-7cde-8f01-23456789abcd",
            title: "Brand strategy",
            collection: "services",
            href: "/services",
            status: "in_review",
            section: "Service",
            owner: "Alex Admin",
            updated_at: "2026-12-15T10:30:00Z",
          },
          {
            id: "e1234567-89ab-7cde-8f01-23456789abcd",
            title: "Discovery",
            collection: "service-categories",
            href: "/services",
            status: "draft",
            section: "Service",
            owner: null,
            updated_at: "2026-12-14T09:00:00Z",
          },
        ],
      },
    },
    approvals: {
      active: 3,
      next_expiry: "2026-12-18",
      expiring: [
        {
          id: "11234567-89ab-7cde-8f01-23456789abcd",
          record_title: "Example project",
          record_kind: "Project approval",
          href: "/projects/81234567-89ab-7cde-8f01-23456789abcd",
          expires_on: "2026-12-18",
          days_left: 3,
        },
        {
          id: "21234567-89ab-7cde-8f01-23456789abcd",
          record_title: "Testimonial",
          record_kind: "Proof approval",
          href: "/proof-items/91234567-89ab-7cde-8f01-23456789abcd",
          expires_on: "2026-12-29",
          days_left: 14,
        },
      ],
    },
    media: { total: 7, private: 2 },
    enquiries: {
      total: 12,
      new: 2,
      in_progress: 3,
      closed: 7,
      oldest_unanswered_days: 4,
    },
    staff: {
      active: 4,
      mfa_enrolled: 3,
      pending_invites: [
        {
          id: INVITE_ID,
          name: "New Staff",
          email: "new.staff@example.org",
          role: "Editor",
          expires_at: "2026-12-22T10:00:00Z",
        },
      ],
    },
    activity: {
      publishes: 5,
      edits: 9,
      contributors: 3,
      last_change_at: "2026-12-15T11:45:00Z",
    },
    recent_activity: [
      {
        id: "c1234567-89ab-7cde-8f01-23456789abcd",
        summary: "Version published.",
        actor: "Alex Admin",
        created_at: "2026-12-15T11:45:00Z",
      },
      {
        id: "f1234567-89ab-7cde-8f01-23456789abcd",
        summary: "Media metadata updated.",
        actor: null,
        created_at: "2026-12-14T16:20:00Z",
      },
    ],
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
