import { describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import { ApiError, type ApiResult } from "@/lib/api/errors";
import {
  adminInvite,
  approval,
  enquiryDetail,
  mediaItem,
  staffUser,
  APPROVAL_ID,
  ENQUIRY_ID,
  INVITE_ID,
  MEDIA_ID,
  STAFF_ID,
  VERSION_ID,
} from "@/test/admin";
import {
  handleAddEnquiryNote,
  handleCompleteMediaUpload,
  handleCreateInvite,
  handleDeleteEnquiry,
  handleDeleteMedia,
  handleRecordApproval,
  handleResendInvite,
  handleResetMfa,
  handleRevokeApproval,
  handleRevokeInvite,
  handleSendPasswordReset,
  handleUpdateEnquiry,
  handleUpdateMedia,
  handleUpdateUser,
  type ServiceActionApi,
} from "./service-actions";

const client = {} as ApiClient;

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data, status: 200, headers: new Headers() };
}

function fail(error: ApiError): ApiResult<never> {
  return { ok: false, error, status: error.status };
}

function apiError(
  code: ConstructorParameters<typeof ApiError>[0]["code"],
  status: number,
  extras: Partial<ConstructorParameters<typeof ApiError>[0]> = {},
): ApiError {
  return new ApiError({ code, status, message: code, ...extras });
}

function fakeApi(overrides: Partial<ServiceActionApi> = {}): ServiceActionApi {
  return {
    completeUpload: async () => ok(mediaItem()),
    updateMedia: async () => ok(mediaItem()),
    deleteMedia: async () => ok(null),
    createApproval: async () => ok(approval()),
    revokeApproval: async () => ok(approval({ revoked_at: "2026-11-29T10:00:00Z", active: false })),
    updateEnquiry: async () => ok(enquiryDetail()),
    addEnquiryNote: async () =>
      ok({
        id: "d1234567-89ab-7cde-8f01-23456789abcd",
        body: "Called the client.",
        author: { id: STAFF_ID, name: "Sam Staff" },
        created_at: "2026-11-29T10:00:00Z",
      }),
    deleteEnquiry: async () => ok(null),
    createInvite: async () => ok(inviteCreated()),
    resendInvite: async () => ok({ status: "accepted" as const }),
    revokeInvite: async () => ok(null),
    updateUser: async () => ok(staffUser()),
    requestPasswordReset: async () => ok({ status: "accepted" as const }),
    resetUserMfa: async () => ok({ status: "accepted" as const }),
    ...overrides,
  };
}

function inviteCreated() {
  return {
    id: INVITE_ID,
    name: "New Staff",
    email: "new.staff@example.org",
    role: "Editor" as const,
    expires_at: "2026-12-05T10:00:00Z",
    created_at: "2026-11-28T10:00:00Z",
  };
}

const base = { client, role: "Admin" as const };

const upload = {
  bucket: "media-public",
  objectKey: "abc123.png",
  originalFilename: "team.png",
  mimeType: "image/png",
  byteSize: 2048,
  checksum: "b".repeat(64),
  altText: "Team at a desk",
  visibility: "public" as const,
  width: 1200,
  height: 800,
};

describe("admin media actions", () => {
  it("completes a public upload with the presigned bucket and checksum", async () => {
    const completeUpload = vi.fn<ServiceActionApi["completeUpload"]>(async () =>
      ok(mediaItem()),
    );

    const state = await handleCompleteMediaUpload({
      ...base,
      api: fakeApi({ completeUpload }),
      ...upload,
    });

    expect(state).toMatchObject({
      status: "success",
      message: expect.stringContaining("uploaded"),
    });
    expect(completeUpload).toHaveBeenCalledWith(client, {
      bucket: "media-public",
      object_key: "abc123.png",
      original_filename: "team.png",
      mime_type: "image/png",
      byte_size: 2048,
      checksum: "b".repeat(64),
      width: 1200,
      height: 800,
      alt_text: "Team at a desk",
      visibility: "public",
    });
  });

  it("lets an Editor upload, but refuses a public image without alt text", async () => {
    const completeUpload = vi.fn<ServiceActionApi["completeUpload"]>(async () =>
      ok(mediaItem()),
    );

    const editor = await handleCompleteMediaUpload({
      ...base,
      role: "Editor",
      api: fakeApi({ completeUpload }),
      ...upload,
    });

    expect(editor).toMatchObject({
      status: "success",
    });

    const missingAlt = await handleCompleteMediaUpload({
      ...base,
      role: "Editor",
      api: fakeApi({ completeUpload }),
      ...upload,
      altText: "  ",
    });

    expect(missingAlt).toMatchObject({
      status: "error",
      issue: { kind: "validation", fields: { alt_text: expect.any(String) } },
    });
    expect(completeUpload).toHaveBeenCalledTimes(1);
  });

  it("surfaces a 422 field error from upload completion", async () => {
    const state = await handleCompleteMediaUpload({
      ...base,
      api: fakeApi({
        completeUpload: async () =>
          fail(
            apiError("validation_error", 422, {
              fields: {
                object_key: "The upload has not completed for this object key.",
              },
            }),
          ),
      }),
      ...upload,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { object_key: expect.any(String) },
      },
    });
  });

  it("updates metadata and keeps the media_in_use guard readable", async () => {
    const updateMedia = vi.fn<ServiceActionApi["updateMedia"]>(async () =>
      ok(mediaItem({ visibility: "private", alt_text: null, width: null, height: null })),
    );

    const saved = await handleUpdateMedia({
      ...base,
      role: "Editor",
      api: fakeApi({ updateMedia }),
      id: MEDIA_ID,
      originalFilename: "evidence.pdf",
      altText: null,
      visibility: "private",
      width: null,
      height: null,
    });

    expect(saved).toMatchObject({
      status: "success",
      redirectTo: `/admin/media/${MEDIA_ID}?notice=media-saved`,
    });
    expect(updateMedia).toHaveBeenCalledWith(
      client,
      { path: { id: MEDIA_ID } },
      {
        alt_text: null,
        visibility: "private",
        original_filename: "evidence.pdf",
        width: null,
        height: null,
      },
    );

    const refused = await handleUpdateMedia({
      ...base,
      api: fakeApi({
        updateMedia: async () => fail(apiError("media_in_use", 409)),
      }),
      id: MEDIA_ID,
      originalFilename: "evidence.pdf",
      altText: "Approval evidence",
      visibility: "public",
      width: null,
      height: null,
    });

    expect(refused).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "media_in_use" },
    });
  });

  it("requires confirmation before deleting and refuses Editors", async () => {
    const deleteMedia = vi.fn<ServiceActionApi["deleteMedia"]>(async () =>
      ok(null),
    );

    const unconfirmed = await handleDeleteMedia({
      ...base,
      api: fakeApi({ deleteMedia }),
      id: MEDIA_ID,
      confirmed: false,
    });

    expect(unconfirmed).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(deleteMedia).not.toHaveBeenCalled();

    const editor = await handleDeleteMedia({
      ...base,
      role: "Editor",
      api: fakeApi({ deleteMedia }),
      id: MEDIA_ID,
      confirmed: true,
    });

    expect(editor).toMatchObject({ status: "error", issue: { kind: "forbidden" } });
    expect(deleteMedia).not.toHaveBeenCalled();

    const deleted = await handleDeleteMedia({
      ...base,
      api: fakeApi({ deleteMedia }),
      id: MEDIA_ID,
      confirmed: true,
    });

    expect(deleted).toMatchObject({
      status: "success",
      redirectTo: "/admin/media?notice=media-deleted",
    });
    expect(deleteMedia).toHaveBeenCalledWith(client, { path: { id: MEDIA_ID } });
  });
});

describe("admin approval actions", () => {
  const record = {
    subject: "project" as const,
    versionId: VERSION_ID,
    approvedBy: "Jordan Client",
    approvedOn: "2026-11-01",
    expiresOn: "2027-05-01" as string | null,
    evidenceMediaId: MEDIA_ID,
  };

  it("records a project approval with an expiry and evidence", async () => {
    const createApproval = vi.fn<ServiceActionApi["createApproval"]>(async () =>
      ok(approval()),
    );

    const state = await handleRecordApproval({
      ...base,
      api: fakeApi({ createApproval }),
      ...record,
    });

    expect(state).toMatchObject({
      status: "success",
      redirectTo: "/admin/approvals?notice=approval-recorded",
    });
    expect(createApproval).toHaveBeenCalledWith(client, {
      project_version_id: VERSION_ID,
      approved_by: "Jordan Client",
      approved_on: "2026-11-01",
      expires_on: "2027-05-01",
      evidence_media_id: MEDIA_ID,
    });
  });

  it("records a proof-item approval without an expiry", async () => {
    const createApproval = vi.fn<ServiceActionApi["createApproval"]>(async () =>
      ok(approval({ project_version_id: null, proof_item_version_id: VERSION_ID, expires_on: null })),
    );

    await handleRecordApproval({
      ...base,
      api: fakeApi({ createApproval }),
      ...record,
      subject: "proof-item",
      expiresOn: null,
    });

    expect(createApproval).toHaveBeenCalledWith(client, {
      proof_item_version_id: VERSION_ID,
      approved_by: "Jordan Client",
      approved_on: "2026-11-01",
      expires_on: null,
      evidence_media_id: MEDIA_ID,
    });
  });

  it("validates the version, dates and evidence before calling the API", async () => {
    const createApproval = vi.fn<ServiceActionApi["createApproval"]>();

    const state = await handleRecordApproval({
      ...base,
      api: fakeApi({ createApproval }),
      ...record,
      versionId: "not-a-uuid",
      approvedOn: "2026-03-01",
      expiresOn: "2026-01-01",
      evidenceMediaId: "",
      approvedBy: "   ",
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: {
          version_id: expect.any(String),
          expires_on: expect.any(String),
          evidence_media_id: expect.any(String),
          approved_by: expect.any(String),
        },
      },
    });
    expect(createApproval).not.toHaveBeenCalled();

    const badDate = await handleRecordApproval({
      ...base,
      api: fakeApi({ createApproval }),
      ...record,
      approvedOn: "2026-02-30",
    });

    expect(badDate).toMatchObject({
      status: "error",
      issue: { kind: "validation", fields: { approved_on: expect.any(String) } },
    });
    expect(createApproval).not.toHaveBeenCalled();
  });

  it("refuses Editors without calling the API", async () => {
    const createApproval = vi.fn<ServiceActionApi["createApproval"]>();

    const state = await handleRecordApproval({
      ...base,
      role: "Editor",
      api: fakeApi({ createApproval }),
      ...record,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "forbidden" },
    });
    expect(createApproval).not.toHaveBeenCalled();
  });

  it("revokes an approval and reports an already-revoked record", async () => {
    const revokeApproval = vi.fn<ServiceActionApi["revokeApproval"]>(async () =>
      ok(approval({ revoked_at: "2026-11-29T10:00:00Z", active: false })),
    );

    const revoked = await handleRevokeApproval({
      ...base,
      api: fakeApi({ revokeApproval }),
      id: APPROVAL_ID,
    });

    expect(revoked).toMatchObject({
      status: "success",
      redirectTo: "/admin/approvals?notice=approval-revoked",
    });
    expect(revokeApproval).toHaveBeenCalledWith(client, {
      path: { id: APPROVAL_ID },
    });

    const refused = await handleRevokeApproval({
      ...base,
      api: fakeApi({
        revokeApproval: async () => fail(apiError("invalid_state", 409)),
      }),
      id: APPROVAL_ID,
    });

    expect(refused).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "invalid_state" },
    });

    const editor = await handleRevokeApproval({
      ...base,
      role: "Editor",
      api: fakeApi({ revokeApproval }),
      id: APPROVAL_ID,
    });

    expect(editor).toMatchObject({
      status: "error",
      issue: { kind: "forbidden" },
    });
  });
});

describe("admin enquiry actions", () => {
  it("updates the status and London first-reply time", async () => {
    const updateEnquiry = vi.fn<ServiceActionApi["updateEnquiry"]>(async () =>
      ok(enquiryDetail({ status: "In progress", first_replied_at: "2026-11-29T10:30:00Z" })),
    );

    const state = await handleUpdateEnquiry({
      ...base,
      api: fakeApi({ updateEnquiry }),
      id: ENQUIRY_ID,
      status: "In progress",
      firstRepliedAtLocal: "2026-11-29T10:30",
    });

    expect(state).toMatchObject({
      status: "success",
      redirectTo: `/admin/enquiries/${ENQUIRY_ID}?notice=enquiry-saved`,
    });
    expect(updateEnquiry).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { status: "In progress", first_replied_at: "2026-11-29T10:30:00.000Z" },
    );
  });

  it("clears the first reply when the field is blank", async () => {
    const updateEnquiry = vi.fn<ServiceActionApi["updateEnquiry"]>(async () =>
      ok(enquiryDetail({ first_replied_at: null })),
    );

    await handleUpdateEnquiry({
      ...base,
      api: fakeApi({ updateEnquiry }),
      id: ENQUIRY_ID,
      status: "Closed",
      firstRepliedAtLocal: "",
    });

    expect(updateEnquiry).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { status: "Closed", first_replied_at: null },
    );
  });

  it("rejects an invalid status or reply time without calling the API", async () => {
    const updateEnquiry = vi.fn<ServiceActionApi["updateEnquiry"]>();

    const state = await handleUpdateEnquiry({
      ...base,
      api: fakeApi({ updateEnquiry }),
      id: ENQUIRY_ID,
      status: "Bogus" as never,
      firstRepliedAtLocal: "2026-02-30T10:00",
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: {
          status: expect.any(String),
          first_replied_at: expect.any(String),
        },
      },
    });
    expect(updateEnquiry).not.toHaveBeenCalled();
  });

  it("adds a trimmed note and refuses an empty note", async () => {
    const addEnquiryNote = vi.fn<ServiceActionApi["addEnquiryNote"]>(async () =>
      ok({
        id: "d1234567-89ab-7cde-8f01-23456789abcd",
        body: "Called the client.",
        author: null,
        created_at: "2026-11-29T10:00:00Z",
      }),
    );

    const added = await handleAddEnquiryNote({
      ...base,
      api: fakeApi({ addEnquiryNote }),
      id: ENQUIRY_ID,
      body: "  Called the client.  ",
    });

    expect(added).toMatchObject({
      status: "success",
      redirectTo: `/admin/enquiries/${ENQUIRY_ID}?notice=enquiry-note`,
    });
    expect(addEnquiryNote).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { body: "Called the client." },
    );

    const empty = await handleAddEnquiryNote({
      ...base,
      api: fakeApi({ addEnquiryNote }),
      id: ENQUIRY_ID,
      body: "   ",
    });

    expect(empty).toMatchObject({
      status: "error",
      issue: { kind: "validation", fields: { body: expect.any(String) } },
    });
    expect(addEnquiryNote).toHaveBeenCalledTimes(1);
  });

  it("requires explicit confirmation for a hard delete", async () => {
    const deleteEnquiry = vi.fn<ServiceActionApi["deleteEnquiry"]>(async () =>
      ok(null),
    );

    const refused = await handleDeleteEnquiry({
      ...base,
      api: fakeApi({ deleteEnquiry }),
      id: ENQUIRY_ID,
      confirmed: false,
    });

    expect(refused).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(deleteEnquiry).not.toHaveBeenCalled();

    const deleted = await handleDeleteEnquiry({
      ...base,
      api: fakeApi({ deleteEnquiry }),
      id: ENQUIRY_ID,
      confirmed: true,
    });

    expect(deleted).toMatchObject({
      status: "success",
      redirectTo: "/admin/enquiries?notice=enquiry-deleted",
    });

    const editor = await handleDeleteEnquiry({
      ...base,
      role: "Editor",
      api: fakeApi({ deleteEnquiry }),
      id: ENQUIRY_ID,
      confirmed: true,
    });

    expect(editor).toMatchObject({
      status: "error",
      issue: { kind: "forbidden" },
    });
  });
});

describe("admin staff actions", () => {
  it("creates an invite with a trimmed name and lower-case email", async () => {
    const createInvite = vi.fn<ServiceActionApi["createInvite"]>(async () =>
      ok(inviteCreated()),
    );

    const state = await handleCreateInvite({
      ...base,
      api: fakeApi({ createInvite }),
      name: "  New Staff ",
      email: " New.Staff@Example.org ",
      inviteRole: "Editor",
    });

    expect(state).toMatchObject({
      status: "success",
      redirectTo: "/admin/users?notice=invited",
    });
    expect(createInvite).toHaveBeenCalledWith(client, {
      name: "New Staff",
      email: "new.staff@example.org",
      role: "Editor",
    });
  });

  it("validates the invite name and email before calling the API", async () => {
    const createInvite = vi.fn<ServiceActionApi["createInvite"]>();

    const state = await handleCreateInvite({
      ...base,
      api: fakeApi({ createInvite }),
      name: "Bad\nName",
      email: "not-an-email",
      inviteRole: "Editor",
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: {
          name: expect.any(String),
          email: expect.any(String),
        },
      },
    });
    expect(createInvite).not.toHaveBeenCalled();
  });

  it("maps an email conflict to a state issue", async () => {
    const state = await handleCreateInvite({
      ...base,
      api: fakeApi({
        createInvite: async () => fail(apiError("email_conflict", 409)),
      }),
      name: "New Staff",
      email: "new.staff@example.org",
      inviteRole: "Editor",
    });

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "email_conflict" },
    });
    expect(state.status === "error" && state.issue.message).toContain(
      "already belongs",
    );
  });

  it("resends and revokes invites", async () => {
    const resendInvite = vi.fn<ServiceActionApi["resendInvite"]>(async () =>
      ok({ status: "accepted" as const }),
    );
    const revokeInvite = vi.fn<ServiceActionApi["revokeInvite"]>(async () =>
      ok(null),
    );

    expect(
      await handleResendInvite({
        ...base,
        api: fakeApi({ resendInvite }),
        id: INVITE_ID,
      }),
    ).toMatchObject({
      status: "success",
      redirectTo: "/admin/users?notice=invite-resent",
    });
    expect(
      await handleRevokeInvite({
        ...base,
        api: fakeApi({ revokeInvite }),
        id: INVITE_ID,
      }),
    ).toMatchObject({
      status: "success",
      redirectTo: "/admin/users?notice=invite-revoked",
    });
    expect(resendInvite).toHaveBeenCalledTimes(1);
    expect(revokeInvite).toHaveBeenCalledTimes(1);
  });

  it("changes a role and disables a user", async () => {
    const updateUser = vi.fn<ServiceActionApi["updateUser"]>(async () =>
      ok(staffUser({ role: "Admin" })),
    );

    await handleUpdateUser({
      ...base,
      api: fakeApi({ updateUser }),
      id: STAFF_ID,
      newRole: "Admin",
    });

    expect(updateUser).toHaveBeenCalledWith(
      client,
      { path: { id: STAFF_ID } },
      { role: "Admin" },
    );

    const disabled = vi.fn<ServiceActionApi["updateUser"]>(async () =>
      ok(staffUser({ disabled_at: "2026-11-29T10:00:00Z" })),
    );

    await handleUpdateUser({
      ...base,
      api: fakeApi({ updateUser: disabled }),
      id: STAFF_ID,
      disabled: true,
    });

    expect(disabled).toHaveBeenCalledWith(
      client,
      { path: { id: STAFF_ID } },
      { disabled: true },
    );
  });

  it("explains the last-Admin guard", async () => {
    const state = await handleUpdateUser({
      ...base,
      api: fakeApi({
        updateUser: async () => fail(apiError("last_admin", 409)),
      }),
      id: STAFF_ID,
      newRole: "Editor",
    });

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "last_admin" },
    });
    expect(state.status === "error" && state.issue.message).toContain(
      "last active Admin",
    );
  });

  it("sends password and MFA resets with their dependency states", async () => {
    const requestPasswordReset = vi.fn<
      ServiceActionApi["requestPasswordReset"]
    >(async () => ok({ status: "accepted" as const }));
    const resetUserMfa = vi.fn<ServiceActionApi["resetUserMfa"]>(async () =>
      ok({ status: "accepted" as const }),
    );

    expect(
      await handleSendPasswordReset({
        ...base,
        api: fakeApi({ requestPasswordReset }),
        id: STAFF_ID,
      }),
    ).toMatchObject({
      status: "success",
      redirectTo: "/admin/users?notice=password-reset",
    });

    const unavailable = await handleSendPasswordReset({
      ...base,
      api: fakeApi({
        requestPasswordReset: async () =>
          fail(apiError("dependency_unavailable", 503)),
      }),
      id: STAFF_ID,
    });

    expect(unavailable).toMatchObject({
      status: "error",
      issue: { kind: "unavailable" },
    });

    expect(
      await handleResetMfa({
        ...base,
        api: fakeApi({ resetUserMfa }),
        id: STAFF_ID,
      }),
    ).toMatchObject({
      status: "success",
      redirectTo: "/admin/users?notice=mfa-reset",
    });

    const conflict = await handleResetMfa({
      ...base,
      api: fakeApi({
        resetUserMfa: async () => fail(apiError("invalid_state", 409)),
      }),
      id: STAFF_ID,
    });

    expect(conflict).toMatchObject({
      status: "error",
      issue: { kind: "state" },
    });
  });

  it("refuses an Editor on every staff action", async () => {
    const api = fakeApi();
    const editor = { ...base, role: "Editor" as const, api };

    for (const state of [
      await handleCreateInvite({
        ...editor,
        name: "New Staff",
        email: "new@example.org",
        inviteRole: "Editor",
      }),
      await handleResendInvite({ ...editor, id: INVITE_ID }),
      await handleRevokeInvite({ ...editor, id: INVITE_ID }),
      await handleUpdateUser({ ...editor, id: STAFF_ID, newRole: "Admin" }),
      await handleSendPasswordReset({ ...editor, id: STAFF_ID }),
      await handleResetMfa({ ...editor, id: STAFF_ID }),
    ]) {
      expect(state).toMatchObject({
        status: "error",
        issue: { kind: "forbidden" },
      });
    }
  });

  it("keeps an invite in the fixtures shape", () => {
    expect(adminInvite().email).toBe("new.staff@example.org");
  });
});
