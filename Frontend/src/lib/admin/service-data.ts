import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type { ApiResult } from "@/lib/api/errors";
import {
  getDashboard,
  getEnquiry,
  getMedia,
  getMediaSignedUrl,
  listApprovals,
  listAudit,
  listContent,
  listEnquiries,
  listInvites,
  listMedia,
  listUsers,
} from "@/lib/api/services";
import type { components } from "@/lib/api/schema";
import { identityLabel } from "./collections";
import {
  approvalListApiQuery,
  auditListApiQuery,
  enquiryListApiQuery,
  inviteListApiQuery,
  mediaListApiQuery,
  userListApiQuery,
  OPTION_PAGE_SIZE,
  type ApprovalListQuery,
  type AuditListQuery,
  type EnquiryListQuery,
  type InviteListQuery,
  type MediaListQuery,
  type UserListQuery,
} from "./filters";

export type MediaList = components["schemas"]["MediaList"];
export type Media = components["schemas"]["Media"];
export type SignedUrl = components["schemas"]["SignedUrl"];
export type ApprovalList = components["schemas"]["ApprovalList"];
export type EnquiryList = components["schemas"]["EnquiryList"];
export type EnquiryDetail = components["schemas"]["EnquiryDetail"];
export type AdminUserList = components["schemas"]["AdminUserList"];
export type InviteList = components["schemas"]["InviteList"];
export type AuditList = components["schemas"]["AuditList"];
export type Dashboard = components["schemas"]["Dashboard"];

export type Option = { id: string; label: string };

export type ApprovalOptions = {
  projectVersions: Option[];
  proofItemVersions: Option[];
  media: Option[];
  /** False when a picker list was truncated or unavailable; the UI says so. */
  versionsComplete: boolean;
  mediaComplete: boolean;
};

/** One aggregate call for the whole overview; Admin-only sections are null for Editors. */
export function loadDashboard(
  client: ApiClient,
): Promise<ApiResult<Dashboard>> {
  return getDashboard(client);
}

export function loadMediaList(
  client: ApiClient,
  query: MediaListQuery,
): Promise<ApiResult<MediaList>> {
  return listMedia(client, { query: mediaListApiQuery(query) });
}

export function loadMediaDetail(
  client: ApiClient,
  id: string,
): Promise<ApiResult<Media>> {
  return getMedia(client, { path: { id } });
}

/** The signed URL is issued per read; private evidence links expire quickly. */
export function loadMediaPreview(
  client: ApiClient,
  id: string,
): Promise<ApiResult<SignedUrl>> {
  return getMediaSignedUrl(client, {
    path: { id },
    query: { expires_in: 300 },
  });
}

export function loadApprovalList(
  client: ApiClient,
  query: ApprovalListQuery,
): Promise<ApiResult<ApprovalList>> {
  return listApprovals(client, { query: approvalListApiQuery(query) });
}

export function loadEnquiryList(
  client: ApiClient,
  query: EnquiryListQuery,
): Promise<ApiResult<EnquiryList>> {
  return listEnquiries(client, { query: enquiryListApiQuery(query) });
}

export function loadEnquiryDetail(
  client: ApiClient,
  id: string,
): Promise<ApiResult<EnquiryDetail>> {
  return getEnquiry(client, { path: { id } });
}

export function loadStaffList(
  client: ApiClient,
  query: UserListQuery,
): Promise<ApiResult<AdminUserList>> {
  return listUsers(client, { query: userListApiQuery(query) });
}

export function loadInviteList(
  client: ApiClient,
  query: InviteListQuery,
): Promise<ApiResult<InviteList>> {
  return listInvites(client, { query: inviteListApiQuery(query) });
}

export function loadAuditList(
  client: ApiClient,
  query: AuditListQuery,
): Promise<ApiResult<AuditList>> {
  return listAudit(client, { query: auditListApiQuery(query) });
}

/**
 * Approval targets come from the project and proof-item summaries, which carry
 * the current draft and published version ids. Older versions can still be
 * approved by entering their id, which the backend validates.
 */
export async function loadApprovalOptions(
  client: ApiClient,
): Promise<ApprovalOptions> {
  const [projects, proofItems, media] = await Promise.all([
    listContent(client, {
      path: { collection: "projects" },
      query: { limit: OPTION_PAGE_SIZE },
    }),
    listContent(client, {
      path: { collection: "proof-items" },
      query: { limit: OPTION_PAGE_SIZE },
    }),
    listMedia(client, {
      query: { limit: OPTION_PAGE_SIZE, visibility: "private" },
    }),
  ]);

  const projectVersions: Option[] = [];
  const proofItemVersions: Option[] = [];
  let versionsComplete = true;

  for (const source of [
    { collection: "projects" as const, result: projects },
    { collection: "proof-items" as const, result: proofItems },
  ]) {
    const versions =
      source.collection === "projects" ? projectVersions : proofItemVersions;

    if (!source.result.ok) {      versionsComplete = false;
      continue;
    }

    if (source.result.data.next_cursor) {
      versionsComplete = false;
    }

    for (const item of source.result.data.items) {
      const label = `${identityLabel(item)} · ${source.collection}`;

      if (item.draft_version_id) {
        versions.push({
          id: item.draft_version_id,
          label: `${label} — draft version`,
        });
      }

      if (item.published_version_id) {
        versions.push({
          id: item.published_version_id,
          label: `${label} — published version`,
        });
      }
    }
  }

  const mediaOptions = media.ok
    ? media.data.items
        .filter((item) => !item.deleted_at && item.visibility === "private")
        .map((item) => ({
          id: item.id,
          label: `${item.original_filename} · ${item.byte_size} bytes`,
        }))
    : [];

  return {
    projectVersions,
    proofItemVersions,
    media: mediaOptions,
    versionsComplete,
    mediaComplete: media.ok && !media.data.next_cursor,
  };
}
