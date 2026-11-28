import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type { ApiError } from "@/lib/api/errors";
import {
  addEnquiryNote,
  completeMediaUpload,
  createApproval,
  createInvite,
  deleteEnquiry,
  deleteMedia,
  requestPasswordReset,
  resendInvite,
  resetUserMfa,
  revokeApproval,
  revokeInvite,
  updateEnquiry,
  updateMedia,
  updateUser,
} from "@/lib/api/services";
import {
  errorState,
  successState,
  type AdminActionState,
} from "./action-state";
import { canRole, type UserRole } from "./collections";
import {
  ENQUIRY_STATUSES,
  isIsoDate,
  isUuid,
  type EnquiryStatus,
} from "./filters";
import { londonDateTimeToIso } from "./format";
import { issueFromError } from "./issue";
import {
  validateMediaEdit,
  validateMediaMetadata,
  type MediaFieldIssue,
  type MediaVisibility,
} from "./media-rules";

/**
 * The F5 screens call the typed services through this seam so their behaviour
 * can be tested without FastAPI. The defaults are the generated services; the
 * Bearer client is injected by the caller and stays on the server.
 */
export type ServiceActionApi = {
  completeUpload: typeof completeMediaUpload;
  updateMedia: typeof updateMedia;
  deleteMedia: typeof deleteMedia;
  createApproval: typeof createApproval;
  revokeApproval: typeof revokeApproval;
  updateEnquiry: typeof updateEnquiry;
  addEnquiryNote: typeof addEnquiryNote;
  deleteEnquiry: typeof deleteEnquiry;
  createInvite: typeof createInvite;
  resendInvite: typeof resendInvite;
  revokeInvite: typeof revokeInvite;
  updateUser: typeof updateUser;
  requestPasswordReset: typeof requestPasswordReset;
  resetUserMfa: typeof resetUserMfa;
};

export const DEFAULT_SERVICE_ACTION_API: ServiceActionApi = {
  completeUpload: completeMediaUpload,
  updateMedia,
  deleteMedia,
  createApproval,
  revokeApproval,
  updateEnquiry,
  addEnquiryNote,
  deleteEnquiry,
  createInvite,
  resendInvite,
  revokeInvite,
  updateUser,
  requestPasswordReset,
  resetUserMfa,
};

type BaseInput = {
  client: ApiClient;
  api?: ServiceActionApi;
  role: UserRole;
};

function apiOf(input: { api?: ServiceActionApi }): ServiceActionApi {
  return input.api ?? DEFAULT_SERVICE_ACTION_API;
}

function failure(error: ApiError): AdminActionState {
  return errorState(issueFromError(error));
}

function forbidden(action: string): AdminActionState {
  return errorState({
    kind: "forbidden",
    code: "forbidden",
    message: `Admin role required to ${action}. Ask an Admin to continue.`,
  });
}

function validation(issues: MediaFieldIssue[]): AdminActionState {
  return errorState({
    kind: "validation",
    code: "validation_error",
    message: "Check the highlighted fields.",
    fields: Object.fromEntries(issues.map((issue) => [issue.field, issue.message])),
  });
}

function rejectAdmin(role: UserRole, action: string): AdminActionState | null {
  return canRole(role, "publish") ? null : forbidden(action);
}

// --- Media --------------------------------------------------------------

export type CompleteMediaUploadInput = BaseInput & {
  bucket: string;
  objectKey: string;
  originalFilename: string;
  mimeType: string;
  byteSize: number;
  checksum: string;
  altText: string | null;
  visibility: MediaVisibility;
  width: number | null;
  height: number | null;
};

export async function handleCompleteMediaUpload(
  input: CompleteMediaUploadInput,
): Promise<AdminActionState> {
  const bucket = input.bucket.trim();
  const objectKey = input.objectKey.trim();
  const originalFilename = input.originalFilename.trim();
  const altText = input.altText?.trim() || null;
  const issues = validateMediaMetadata({
    visibility: input.visibility,
    mimeType: input.mimeType,
    byteSize: input.byteSize,
    altText,
    originalFilename,
    checksum: input.checksum,
    width: input.width,
    height: input.height,
  });

  if (!bucket) {
    issues.push({ field: "bucket", message: "The upload target is missing." });
  }

  if (!objectKey) {
    issues.push({
      field: "object_key",
      message: "The upload target is missing.",
    });
  }

  if (issues.length > 0) {
    return validation(issues);
  }

  const result = await apiOf(input).completeUpload(input.client, {
    bucket,
    object_key: objectKey,
    original_filename: originalFilename,
    mime_type: input.mimeType.trim().toLowerCase(),
    byte_size: input.byteSize,
    checksum: input.checksum.trim(),
    width: input.width,
    height: input.height,
    alt_text: altText,
    visibility: input.visibility,
  });

  return result.ok
    ? successState("Media uploaded.", "/admin/media?notice=uploaded")
    : failure(result.error);
}

export type UpdateMediaInput = BaseInput & {
  id: string;
  originalFilename: string;
  altText: string | null;
  visibility: MediaVisibility;
  width: number | null;
  height: number | null;
};

export async function handleUpdateMedia(
  input: UpdateMediaInput,
): Promise<AdminActionState> {
  const originalFilename = input.originalFilename.trim();
  const altText = input.altText?.trim() || null;
  const issues = validateMediaEdit({
    visibility: input.visibility,
    altText,
    originalFilename,
    width: input.width,
    height: input.height,
  });

  if (issues.length > 0) {
    return validation(issues);
  }

  const result = await apiOf(input).updateMedia(
    input.client,
    { path: { id: input.id } },
    {
      alt_text: altText,
      visibility: input.visibility,
      original_filename: originalFilename,
      width: input.width,
      height: input.height,
    },
  );

  return result.ok
    ? successState(
        "Media metadata updated.",
        `/admin/media/${input.id}?notice=media-saved`,
      )
    : failure(result.error);
}

export type DeleteMediaInput = BaseInput & {
  id: string;
  confirmed: boolean;
};

export async function handleDeleteMedia(
  input: DeleteMediaInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "delete media");

  if (refusal) {
    return refusal;
  }

  if (!input.confirmed) {
    return validation([
      {
        field: "confirm",
        message:
          "Confirm the delete. Media referenced by content cannot be deleted.",
      },
    ]);
  }

  const result = await apiOf(input).deleteMedia(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState("Media soft-deleted.", "/admin/media?notice=media-deleted")
    : failure(result.error);
}

// --- Approvals ----------------------------------------------------------

export type ApprovalSubject = "project" | "proof-item";

export type RecordApprovalInput = BaseInput & {
  subject: ApprovalSubject;
  versionId: string;
  approvedBy: string;
  approvedOn: string;
  expiresOn: string | null;
  evidenceMediaId: string;
};

export async function handleRecordApproval(
  input: RecordApprovalInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "record a client approval");

  if (refusal) {
    return refusal;
  }

  const issues: MediaFieldIssue[] = [];
  const issuesByField = new Map<string, string>();
  const add = (field: string, message: string) => {
    if (!issuesByField.has(field)) {
      issuesByField.set(field, message);
    }
  };

  if (!isUuid(input.versionId)) {
    add("version_id", "Choose a version to approve.");
  }

  if (!input.approvedBy.trim()) {
    add("approved_by", "Enter the client representative's name.");
  } else if (input.approvedBy.trim().length > 200) {
    add("approved_by", "Use at most 200 characters.");
  }

  if (!isIsoDate(input.approvedOn)) {
    add("approved_on", "Enter the date the client approved this version.");
  }

  const expiresOn = input.expiresOn?.trim() || null;

  if (expiresOn) {
    if (!isIsoDate(expiresOn)) {
      add("expires_on", "Enter a valid expiry date, or leave it blank.");
    } else if (isIsoDate(input.approvedOn) && expiresOn < input.approvedOn) {
      add("expires_on", "The expiry cannot be before the approval date.");
    }
  }

  if (!isUuid(input.evidenceMediaId)) {
    add(
      "evidence_media_id",
      "Choose live private media as the approval evidence.",
    );
  }

  for (const [field, message] of issuesByField) {
    issues.push({ field, message });
  }

  if (issues.length > 0) {
    return validation(issues);
  }

  const result =
    input.subject === "project"
      ? await apiOf(input).createApproval(input.client, {
          project_version_id: input.versionId,
          approved_by: input.approvedBy.trim(),
          approved_on: input.approvedOn,
          expires_on: expiresOn,
          evidence_media_id: input.evidenceMediaId,
        })
      : await apiOf(input).createApproval(input.client, {
          proof_item_version_id: input.versionId,
          approved_by: input.approvedBy.trim(),
          approved_on: input.approvedOn,
          expires_on: expiresOn,
          evidence_media_id: input.evidenceMediaId,
        });

  return result.ok
    ? successState(
        "Client approval recorded.",
        "/admin/approvals?notice=approval-recorded",
      )
    : failure(result.error);
}

export async function handleRevokeApproval(
  input: BaseInput & { id: string },
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "revoke a client approval");

  if (refusal) {
    return refusal;
  }

  const result = await apiOf(input).revokeApproval(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState(
        "Client approval revoked.",
        "/admin/approvals?notice=approval-revoked",
      )
    : failure(result.error);
}

// --- Enquiries ----------------------------------------------------------

function isEnquiryStatus(value: string): value is EnquiryStatus {
  return ENQUIRY_STATUSES.includes(value as EnquiryStatus);
}

export type UpdateEnquiryInput = BaseInput & {
  id: string;
  status: string;
  /** `datetime-local` value; an empty string clears the first reply. */
  firstRepliedAtLocal: string;
};

export async function handleUpdateEnquiry(
  input: UpdateEnquiryInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "update an enquiry");

  if (refusal) {
    return refusal;
  }

  const issues: MediaFieldIssue[] = [];

  if (!isEnquiryStatus(input.status)) {
    issues.push({
      field: "status",
      message: "Choose New, In progress or Closed.",
    });
  }

  const local = input.firstRepliedAtLocal.trim();
  const firstRepliedAt = local ? londonDateTimeToIso(local) : null;

  if (local && !firstRepliedAt) {
    issues.push({
      field: "first_replied_at",
      message: "Enter the first-reply time in London time.",
    });
  }

  if (issues.length > 0) {
    return validation(issues);
  }

  const result = await apiOf(input).updateEnquiry(
    input.client,
    { path: { id: input.id } },
    {
      status: input.status as EnquiryStatus,
      first_replied_at: firstRepliedAt,
    },
  );

  return result.ok
    ? successState(
        "Enquiry updated.",
        `/admin/enquiries/${input.id}?notice=enquiry-saved`,
      )
    : failure(result.error);
}

export type AddEnquiryNoteInput = BaseInput & {
  id: string;
  body: string;
};

export async function handleAddEnquiryNote(
  input: AddEnquiryNoteInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "add an enquiry note");

  if (refusal) {
    return refusal;
  }

  const body = input.body.trim();

  if (!body) {
    return validation([{ field: "body", message: "Enter a note." }]);
  }

  if (body.length > 5000) {
    return validation([
      { field: "body", message: "Use at most 5000 characters." },
    ]);
  }

  const result = await apiOf(input).addEnquiryNote(
    input.client,
    { path: { id: input.id } },
    { body },
  );

  return result.ok
    ? successState(
        "Internal note added.",
        `/admin/enquiries/${input.id}?notice=enquiry-note`,
      )
    : failure(result.error);
}

export type DeleteEnquiryInput = BaseInput & {
  id: string;
  confirmed: boolean;
};

export async function handleDeleteEnquiry(
  input: DeleteEnquiryInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "delete an enquiry");

  if (refusal) {
    return refusal;
  }

  if (!input.confirmed) {
    return validation([
      {
        field: "confirm",
        message:
          "Confirm the hard delete. This permanently removes the enquiry and its notes.",
      },
    ]);
  }

  const result = await apiOf(input).deleteEnquiry(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState(
        "Enquiry hard-deleted. Retention no longer applies.",
        "/admin/enquiries?notice=enquiry-deleted",
      )
    : failure(result.error);
}

// --- Staff and invites --------------------------------------------------

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const CONTROL_CHARACTERS = /[\x00-\x1f\x7f]/;

export type CreateInviteInput = BaseInput & {
  name: string;
  email: string;
  inviteRole: string;
};

export async function handleCreateInvite(
  input: CreateInviteInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "invite staff");

  if (refusal) {
    return refusal;
  }

  const name = input.name.trim();
  const email = input.email.trim().toLowerCase();
  const issues: MediaFieldIssue[] = [];

  if (!name) {
    issues.push({ field: "name", message: "Enter the staff member's name." });
  } else if (name.length > 200) {
    issues.push({ field: "name", message: "Use at most 200 characters." });
  } else if (CONTROL_CHARACTERS.test(name)) {
    issues.push({
      field: "name",
      message: "The name cannot contain line breaks or control characters.",
    });
  }

  if (!EMAIL_PATTERN.test(email) || email.length > 320) {
    issues.push({ field: "email", message: "Enter a valid email address." });
  }

  if (input.inviteRole !== "Admin" && input.inviteRole !== "Editor") {
    issues.push({ field: "role", message: "Choose Admin or Editor." });
  }

  if (issues.length > 0) {
    return validation(issues);
  }

  const result = await apiOf(input).createInvite(input.client, {
    name,
    email,
    role: input.inviteRole as UserRole,
  });

  return result.ok
    ? successState(
        "Invite created and queued for delivery.",
        "/admin/users?notice=invited",
      )
    : failure(result.error);
}

export async function handleResendInvite(
  input: BaseInput & { id: string },
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "resend an invite");

  if (refusal) {
    return refusal;
  }

  const result = await apiOf(input).resendInvite(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState(
        "Invite queued for delivery again.",
        "/admin/users?notice=invite-resent",
      )
    : failure(result.error);
}

export async function handleRevokeInvite(
  input: BaseInput & { id: string },
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "revoke an invite");

  if (refusal) {
    return refusal;
  }

  const result = await apiOf(input).revokeInvite(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState("Invite revoked.", "/admin/users?notice=invite-revoked")
    : failure(result.error);
}

export type UpdateUserInput = BaseInput & {
  id: string;
  newRole?: string;
  disabled?: boolean;
};

export async function handleUpdateUser(
  input: UpdateUserInput,
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "change a staff account");

  if (refusal) {
    return refusal;
  }

  if (input.newRole === undefined && input.disabled === undefined) {
    return validation([
      {
        field: "change",
        message: "Choose a new role, or disable or enable the account.",
      },
    ]);
  }

  if (
    input.newRole !== undefined &&
    input.newRole !== "Admin" &&
    input.newRole !== "Editor"
  ) {
    return validation([{ field: "role", message: "Choose Admin or Editor." }]);
  }

  const body: { role?: UserRole; disabled?: boolean } = {};

  if (input.newRole !== undefined) {
    body.role = input.newRole as UserRole;
  }

  if (input.disabled !== undefined) {
    body.disabled = input.disabled;
  }

  const result = await apiOf(input).updateUser(
    input.client,
    { path: { id: input.id } },
    body,
  );

  return result.ok
    ? successState(
        "Staff account updated.",
        "/admin/users?notice=user-updated",
      )
    : failure(result.error);
}

export async function handleSendPasswordReset(
  input: BaseInput & { id: string },
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "send a password reset");

  if (refusal) {
    return refusal;
  }

  const result = await apiOf(input).requestPasswordReset(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState(
        "Password-reset email queued for delivery.",
        "/admin/users?notice=password-reset",
      )
    : failure(result.error);
}

export async function handleResetMfa(
  input: BaseInput & { id: string },
): Promise<AdminActionState> {
  const refusal = rejectAdmin(input.role, "reset MFA");

  if (refusal) {
    return refusal;
  }

  const result = await apiOf(input).resetUserMfa(input.client, {
    path: { id: input.id },
  });

  return result.ok
    ? successState(
        "TOTP factors removed; the user must enrol again at next sign-in.",
        "/admin/users?notice=mfa-reset",
      )
    : failure(result.error);
}
