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
