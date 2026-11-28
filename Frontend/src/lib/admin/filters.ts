import type { components } from "@/lib/api/schema";

export type EnquiryStatus = components["schemas"]["EnquiryStatus"];

export const SERVICE_PAGE_SIZE = 20;
export const OPTION_PAGE_SIZE = 100;

export const APPROVAL_STATUSES = ["active", "expired", "revoked"] as const;
export type ApprovalStatus = (typeof APPROVAL_STATUSES)[number];

export const INVITE_STATUSES = [
  "pending",
  "accepted",
  "expired",
  "revoked",
] as const;
export type InviteStatus = (typeof INVITE_STATUSES)[number];

export const ENQUIRY_STATUSES: readonly EnquiryStatus[] = [
  "New",
  "In progress",
  "Closed",
];

export type SearchParamsInput = Record<
  string,
  string | string[] | undefined
>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function text(
  value: string | string[] | undefined,
  maxLength: number,
): string | undefined {
  const candidate = first(value)?.trim();

  return candidate ? candidate.slice(0, maxLength) : undefined;
}

function uuid(value: string | string[] | undefined): string | undefined {
  const candidate = first(value)?.trim();

  return candidate && isUuid(candidate) ? candidate : undefined;
}

export function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

/** Accepts only a real calendar date in `YYYY-MM-DD` form. */
export function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }

  const [year, month, day] = value.split("-").map(Number) as [
    number,
    number,
    number,
  ];
  const date = new Date(Date.UTC(year, month - 1, day));

  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  );
}

function date(value: string | string[] | undefined): string | undefined {
  const candidate = first(value)?.trim();

  return candidate && isIsoDate(candidate) ? candidate : undefined;
}

function href(
  path: string,
  values: Record<string, string | undefined>,
): string {
  const params = new URLSearchParams();

  for (const [name, value] of Object.entries(values)) {
    if (value) {
      params.set(name, value);
    }
  }

  const suffix = params.toString();

  return `${path}${suffix ? `?${suffix}` : ""}`;
}

export function dateRangeError(
  from?: string,
  to?: string,
): { field: string; message: string } | null {
  if (!from || !to || from <= to) {
    return null;
  }

  return {
    field: "from",
    message: "The start date must not be after the end date.",
  };
}

// --- Media --------------------------------------------------------------

export type MediaListQuery = {
  q?: string;
  visibility?: "public" | "private";
  cursor?: string;
};

export function parseMediaListQuery(input: SearchParamsInput): MediaListQuery {
  const visibility = first(input.visibility);
  const q = text(input.q, 160);
  const cursor = text(input.cursor, 512);

  return {
    ...(q ? { q } : {}),
    ...(visibility === "public" || visibility === "private"
      ? { visibility }
      : {}),
    ...(cursor ? { cursor } : {}),
  };
}

export function mediaListApiQuery(
  query: MediaListQuery,
  limit = SERVICE_PAGE_SIZE,
) {
  return {
    limit,
    ...(query.q ? { q: query.q } : {}),
    ...(query.visibility ? { visibility: query.visibility } : {}),
    ...(query.cursor ? { cursor: query.cursor } : {}),
  };
}

export function mediaListHref(
  query: MediaListQuery,
  overrides: Partial<MediaListQuery> = {},
): string {
  const merged = { ...query, ...overrides };

  return href("/admin/media", {
    q: merged.q,
    visibility: merged.visibility,
    cursor: merged.cursor,
  });
}

// --- Approvals ----------------------------------------------------------

export type ApprovalListQuery = {
  status?: ApprovalStatus;
  projectVersionId?: string;
  proofItemVersionId?: string;
  cursor?: string;
};

export function parseApprovalListQuery(
  input: SearchParamsInput,
): ApprovalListQuery {
  const status = first(input.status);

  return {
    ...(status && (APPROVAL_STATUSES as readonly string[]).includes(status)
      ? { status: status as ApprovalStatus }
      : {}),
    ...(uuid(input.project_version_id)
      ? { projectVersionId: uuid(input.project_version_id) }
      : {}),
    ...(uuid(input.proof_item_version_id)
      ? { proofItemVersionId: uuid(input.proof_item_version_id) }
      : {}),
    ...(text(input.cursor, 512) ? { cursor: text(input.cursor, 512) } : {}),
  };
}

export function approvalListApiQuery(
  query: ApprovalListQuery,
  limit = SERVICE_PAGE_SIZE,
) {
  return {
    limit,
    ...(query.status ? { status: query.status } : {}),
    ...(query.projectVersionId
      ? { project_version_id: query.projectVersionId }
      : {}),
    ...(query.proofItemVersionId
      ? { proof_item_version_id: query.proofItemVersionId }
      : {}),
    ...(query.cursor ? { cursor: query.cursor } : {}),
  };
}

export function approvalListHref(
  query: ApprovalListQuery,
  overrides: Partial<ApprovalListQuery> = {},
): string {
  const merged = { ...query, ...overrides };

  return href("/admin/approvals", {
    status: merged.status,
    project_version_id: merged.projectVersionId,
    proof_item_version_id: merged.proofItemVersionId,
    cursor: merged.cursor,
  });
}

// --- Enquiries ----------------------------------------------------------

export type EnquiryListQuery = {
  status?: EnquiryStatus;
  q?: string;
  from?: string;
  to?: string;
  cursor?: string;
};

export function parseEnquiryListQuery(
  input: SearchParamsInput,
): EnquiryListQuery {
  const status = first(input.status);

  return {
    ...(status && ENQUIRY_STATUSES.includes(status as EnquiryStatus)
      ? { status: status as EnquiryStatus }
      : {}),
    ...(text(input.q, 200) ? { q: text(input.q, 200) } : {}),
    ...(date(input.from) ? { from: date(input.from) } : {}),
    ...(date(input.to) ? { to: date(input.to) } : {}),
    ...(text(input.cursor, 512) ? { cursor: text(input.cursor, 512) } : {}),
  };
}

export function enquiryListApiQuery(
  query: EnquiryListQuery,
  limit = SERVICE_PAGE_SIZE,
) {
  return {
    limit,
    ...(query.status ? { status: query.status } : {}),
    ...(query.q ? { q: query.q } : {}),
    ...(query.from ? { from: query.from } : {}),
    ...(query.to ? { to: query.to } : {}),
    ...(query.cursor ? { cursor: query.cursor } : {}),
  };
}

export function enquiryListHref(
  query: EnquiryListQuery,
  overrides: Partial<EnquiryListQuery> = {},
): string {
  const merged = { ...query, ...overrides };

  return href("/admin/enquiries", {
    status: merged.status,
    q: merged.q,
    from: merged.from,
    to: merged.to,
    cursor: merged.cursor,
  });
}

/** The export mirrors the visible filters but always starts from the first row. */
export function enquiryExportHref(query: EnquiryListQuery): string {
  return href("/admin/enquiries/export", {
    status: query.status,
    q: query.q,
    from: query.from,
    to: query.to,
  });
}

export function enquiryExportApiQuery(query: EnquiryListQuery) {
  return {
    ...(query.status ? { status: query.status } : {}),
    ...(query.q ? { q: query.q } : {}),
    ...(query.from ? { from: query.from } : {}),
    ...(query.to ? { to: query.to } : {}),
  };
}

// --- Staff and invites --------------------------------------------------

export type UserListQuery = { cursor?: string };
export type InviteListQuery = {
  status: InviteStatus;
  q?: string;
  cursor?: string;
};

export function parseUserListQuery(input: SearchParamsInput): UserListQuery {
  return {
    ...(text(input.cursor, 512) ? { cursor: text(input.cursor, 512) } : {}),
  };
}

export function userListHref(
  query: UserListQuery,
  overrides: Partial<UserListQuery> = {},
): string {
  return href("/admin/users", { cursor: { ...query, ...overrides }.cursor });
}

export function userListApiQuery(
  query: UserListQuery,
  limit = SERVICE_PAGE_SIZE,
) {
  return {
    limit,
    ...(query.cursor ? { cursor: query.cursor } : {}),
  };
}

export function parseInviteListQuery(
  input: SearchParamsInput,
): InviteListQuery {
  const status = first(input.invite_status);

  return {
    status:
      status && (INVITE_STATUSES as readonly string[]).includes(status)
        ? (status as InviteStatus)
        : "pending",
    ...(text(input.invite_q, 200) ? { q: text(input.invite_q, 200) } : {}),
    ...(text(input.invite_cursor, 512)
      ? { cursor: text(input.invite_cursor, 512) }
      : {}),
  };
}

export function inviteListApiQuery(
  query: InviteListQuery,
  limit = SERVICE_PAGE_SIZE,
) {
  return {
    limit,
    status: query.status,
    ...(query.q ? { q: query.q } : {}),
    ...(query.cursor ? { cursor: query.cursor } : {}),
  };
}

export function inviteListHref(
  query: InviteListQuery,
  overrides: Partial<InviteListQuery> = {},
): string {
  const merged = { ...query, ...overrides };

  return href("/admin/users", {
    invite_status: merged.status,
    invite_q: merged.q,
    invite_cursor: merged.cursor,
  });
}

// --- Audit --------------------------------------------------------------

export type AuditListQuery = {
  actorId?: string;
  entityType?: string;
  entityId?: string;
  from?: string;
  to?: string;
  cursor?: string;
};

export function parseAuditListQuery(input: SearchParamsInput): AuditListQuery {
  return {
    ...(uuid(input.actor_id) ? { actorId: uuid(input.actor_id) } : {}),
    ...(text(input.entity_type, 100)
      ? { entityType: text(input.entity_type, 100) }
      : {}),
    ...(uuid(input.entity_id) ? { entityId: uuid(input.entity_id) } : {}),
    ...(date(input.from) ? { from: date(input.from) } : {}),
    ...(date(input.to) ? { to: date(input.to) } : {}),
    ...(text(input.cursor, 512) ? { cursor: text(input.cursor, 512) } : {}),
  };
}

export function auditListApiQuery(
  query: AuditListQuery,
  options: { limit?: number; cursor?: string } = {},
) {
  return {
    limit: options.limit ?? SERVICE_PAGE_SIZE,
    ...(options.cursor ? { cursor: options.cursor } : {}),
    ...(query.actorId ? { actor_id: query.actorId } : {}),
    ...(query.entityType ? { entity_type: query.entityType } : {}),
    ...(query.entityId ? { entity_id: query.entityId } : {}),
    ...(query.from ? { from: query.from } : {}),
    ...(query.to ? { to: query.to } : {}),
  };
}

export function auditListHref(
  query: AuditListQuery,
  overrides: Partial<AuditListQuery> = {},
): string {
  const merged = { ...query, ...overrides };

  return href("/admin/audit", {
    actor_id: merged.actorId,
    entity_type: merged.entityType,
    entity_id: merged.entityId,
    from: merged.from,
    to: merged.to,
    cursor: merged.cursor,
  });
}
