import type { ApiFieldErrors } from "@/lib/api/errors";

export type AdminIssueKind =
  | "session"
  | "mfa"
  | "forbidden"
  | "not_found"
  | "conflict"
  | "validation"
  | "state"
  | "approval"
  | "unavailable"
  | "error";

export type AdminIssue = {
  kind: AdminIssueKind;
  code: string;
  message: string;
  requestId?: string;
  fields?: ApiFieldErrors;
  retryAfterSeconds?: number;
  /** Latest draft id when a 409 version_conflict was recovered. */
  currentVersionId?: string;
  /** Session and MFA failures are redirects, not renderable errors. */
  redirectTo?: string;
};

export type AdminActionState =
  | { status: "idle" }
  | { status: "success"; message: string; redirectTo?: string }
  | { status: "error"; issue: AdminIssue };

export type AdminFormAction = (
  state: AdminActionState,
  formData: FormData,
) => Promise<AdminActionState>;

export const IDLE_ACTION_STATE: AdminActionState = { status: "idle" };

export function successState(
  message: string,
  redirectTo?: string,
): AdminActionState {
  return { status: "success", message, ...(redirectTo ? { redirectTo } : {}) };
}

export function errorState(issue: AdminIssue): AdminActionState {
  return { status: "error", issue };
}

const NOTICES: Readonly<Record<string, string>> = {
  created: "Item created with its first draft.",
  saved: "Draft saved as a new immutable version.",
  submitted: "Draft submitted for review.",
  published: "Version published.",
  unpublished: "Item unpublished; the live version was cloned into a draft.",
  rolledback: "Older version republished.",
  deleted: "Item soft-deleted.",
  ordered: "Collection order published.",
  "legal-approved": "Legal version approved and cloned for publishing.",
  "product-approved": "Product approved for the UK and cloned for publishing.",
  uploaded: "Media uploaded and recorded.",
  "media-saved": "Media metadata updated.",
  "media-deleted": "Media soft-deleted.",
  "approval-recorded": "Client approval recorded.",
  "approval-revoked": "Client approval revoked.",
  "enquiry-saved": "Enquiry updated.",
  "enquiry-note": "Internal note added.",
  "enquiry-deleted": "Enquiry hard-deleted.",
  invited: "Invite created and queued for delivery.",
  "invite-resent": "Invite queued for delivery again.",
  "invite-revoked": "Invite revoked.",
  "user-updated": "Staff account updated.",
  "name-updated": "Staff display name updated.",
  "password-reset": "Password-reset email queued for delivery.",
  "mfa-reset":
    "TOTP factors removed; the user must enrol again at next sign-in.",
};

export function noticeMessage(value: string | undefined): string | null {
  return value ? NOTICES[value] ?? null : null;
}

export function issueFieldEntries(
  issue: AdminIssue,
): [string, string][] {
  return Object.entries(issue.fields ?? {});
}
