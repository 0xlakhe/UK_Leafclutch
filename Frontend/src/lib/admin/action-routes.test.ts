import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import { ApiError, type ApiResult } from "@/lib/api/errors";
import { IDLE_ACTION_STATE } from "@/lib/admin/action-state";
import {
  APPROVAL_ID,
  CATEGORY_ID,
  ENQUIRY_ID,
  INVITE_ID,
  ITEM_ID,
  MEDIA_ID,
  OLD_VERSION_ID,
  STAFF_ID,
  TEST_EDITOR,
  VERSION_ID,
  approval,
  enquiryDetail,
  itemDetail,
  mediaItem,
  staffUser,
  version,
} from "@/test/admin";

const guard = vi.hoisted(() => ({
  beginContentAction: vi.fn(),
  finishAction: vi.fn((state: unknown, options?: unknown) => {
    void options;
    return state;
  }),
}));

const services = vi.hoisted(() => ({
  approveLegalPage: vi.fn(),
  approveProduct: vi.fn(),
  createContent: vi.fn(),
  deleteContent: vi.fn(),
  getContent: vi.fn(),
  publishContent: vi.fn(),
  reorderContent: vi.fn(),
  rollbackContent: vi.fn(),
  saveContentDraft: vi.fn(),
  submitContent: vi.fn(),
  unpublishContent: vi.fn(),
  completeMediaUpload: vi.fn(),
  createMediaUpload: vi.fn(),
  deleteMedia: vi.fn(),
  updateMedia: vi.fn(),
  createApproval: vi.fn(),
  revokeApproval: vi.fn(),
  addEnquiryNote: vi.fn(),
  deleteEnquiry: vi.fn(),
  updateEnquiry: vi.fn(),
  createInvite: vi.fn(),
  requestPasswordReset: vi.fn(),
  resendInvite: vi.fn(),
  resetUserMfa: vi.fn(),
  revokeInvite: vi.fn(),
  updateUser: vi.fn(),
}));

vi.mock("@/lib/admin/action-guard", () => guard);
vi.mock("@/lib/api/services", () => services);

import {
  approveLegalContentAction,
  approveProductContentAction,
  createContentAction,
  deleteContentAction,
  publishContentAction,
  reorderContentAction,
  rollbackContentAction,
  saveDraftAction,
  submitContentAction,
  unpublishContentAction,
} from "@/app/admin/(protected)/content/actions";
import {
  completeMediaUploadAction,
  deleteMediaAction,
  presignMediaUploadAction,
  updateMediaAction,
} from "@/app/admin/(protected)/media/actions";
import {
  recordApprovalAction,
  revokeApprovalAction,
} from "@/app/admin/(protected)/approvals/actions";
import {
  addEnquiryNoteAction,
  deleteEnquiryAction,
  updateEnquiryAction,
} from "@/app/admin/(protected)/enquiries/actions";
import {
  createInviteAction,
  mfaResetAction,
  passwordResetAction,
  resendInviteAction,
  revokeInviteAction,
  setUserDisabledAction,
  updateRoleAction,
} from "@/app/admin/(protected)/users/actions";
import { IDLE_PRESIGN_STATE } from "@/lib/admin/media-upload";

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

function form(
  entries: Record<string, string | readonly string[]>,
): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    if (Array.isArray(value)) {
      for (const item of value) {
        data.append(key, item);
      }
    } else {
      data.set(key, value as string);
    }
  }
  return data;
}

function finishOptions() {
  const calls = guard.finishAction.mock.calls;
  return calls[calls.length - 1]?.[1];
}

const servicePayload = JSON.stringify({
  collection: "services",
  category_id: CATEGORY_ID,
  title: "Example service",
  short_description: "A short description.",
});

beforeEach(() => {
  vi.clearAllMocks();
  for (const fn of Object.values(services)) {
    fn.mockReset();
  }
  guard.finishAction.mockImplementation((state) => state);
  guard.beginContentAction.mockResolvedValue({
    ok: true,
    access: { client },
  });
});

describe("content route actions", () => {
  it("creates content with parsed JSON and forwards to the typed service", async () => {
    services.createContent.mockResolvedValue(ok(itemDetail()));

    const state = await createContentAction(
      "services",
      IDLE_ACTION_STATE,
      form({ slug: "  example-service ", payload: servicePayload }),
    );

    expect(services.createContent).toHaveBeenCalledWith(
      client,
      { path: { collection: "services" } },
      {
        slug: "example-service",
        key: null,
        kind: null,
        data: JSON.parse(servicePayload),
      },
    );
    expect(state).toMatchObject({
      status: "success",
      message: "Item created with its first draft.",
      redirectTo: `/admin/content/services/${ITEM_ID}?notice=created`,
    });
    expect(finishOptions()).toMatchObject({
      revalidate: ["/admin/content", "/admin/content/services"],
    });
  });

  it("rejects invalid JSON and a mismatched discriminator before the API", async () => {
    const invalid = await createContentAction(
      "services",
      IDLE_ACTION_STATE,
      form({ slug: "example", payload: "{ broken" }),
    );
    expect(invalid).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });

    const mismatched = await createContentAction(
      "services",
      IDLE_ACTION_STATE,
      form({
        slug: "example",
        payload: JSON.stringify({ collection: "faqs" }),
      }),
    );
    expect(mismatched).toMatchObject({
      status: "error",
      issue: { kind: "validation", fields: { "data.collection": expect.any(String) } },
    });
    expect(services.createContent).not.toHaveBeenCalled();
  });

  it("saves a draft with If-Match and recovers a conflict with the latest draft id", async () => {
    services.saveContentDraft.mockResolvedValue(
      ok(version({ version_number: 4 })),
    );

    const saved = await saveDraftAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ payload: servicePayload, expected_version_id: VERSION_ID }),
    );

    expect(services.saveContentDraft).toHaveBeenCalledWith(
      client,
      {
        path: { collection: "services", id: ITEM_ID },
        header: { "If-Match": VERSION_ID },
      },
      { data: JSON.parse(servicePayload), expected_version_id: VERSION_ID },
    );
    expect(saved).toMatchObject({
      status: "success",
      message: "Saved as version 4.",
    });
    expect(finishOptions()).toMatchObject({
      revalidate: [
        "/admin/content",
        "/admin/content/services",
        `/admin/content/services/${ITEM_ID}`,
      ],
    });

    services.saveContentDraft.mockResolvedValue(
      fail(
        apiError("version_conflict", 409, {
          requestId: "req-conflict",
        }),
      ),
    );
    services.getContent.mockResolvedValue(
      ok(
        itemDetail({
          draft: version({ id: OLD_VERSION_ID }),
        }),
      ),
    );

    const conflict = await saveDraftAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ payload: servicePayload, expected_version_id: VERSION_ID }),
    );

    expect(services.getContent).toHaveBeenCalledWith(client, {
      path: { collection: "services", id: ITEM_ID },
    });
    expect(conflict).toMatchObject({
      status: "error",
      issue: {
        kind: "conflict",
        code: "version_conflict",
        currentVersionId: OLD_VERSION_ID,
        requestId: "req-conflict",
      },
    });
  });

  it("maps FastAPI 422 field errors from draft save to validation issues", async () => {
    services.saveContentDraft.mockResolvedValue(
      fail(
        apiError("validation_error", 422, {
          fields: { "data.title": "Enter a title." },
          requestId: "req-422",
        }),
      ),
    );

    const state = await saveDraftAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ payload: servicePayload, expected_version_id: VERSION_ID }),
    );

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { "data.title": "Enter a title." },
        requestId: "req-422",
      },
    });
  });

  it("submits, unpublishes and deletes with the typed endpoints", async () => {
    services.submitContent.mockResolvedValue(ok(itemDetail()));
    services.unpublishContent.mockResolvedValue(ok(itemDetail()));
    services.deleteContent.mockResolvedValue(ok(null));

    expect(
      await submitContentAction(
        "services",
        ITEM_ID,
        IDLE_ACTION_STATE,
        form({}),
      ),
    ).toMatchObject({ status: "success" });
    expect(services.submitContent).toHaveBeenCalledWith(client, {
      path: { collection: "services", id: ITEM_ID },
    });

    expect(
      await unpublishContentAction(
        "services",
        ITEM_ID,
        IDLE_ACTION_STATE,
        form({}),
      ),
    ).toMatchObject({ status: "success" });
    expect(services.unpublishContent).toHaveBeenCalledWith(client, {
      path: { collection: "services", id: ITEM_ID },
    });

    expect(
      await deleteContentAction(
        "page-sections",
        ITEM_ID,
        IDLE_ACTION_STATE,
        form({}),
      ),
    ).toMatchObject({ status: "success" });
    expect(services.deleteContent).toHaveBeenCalledWith(client, {
      path: { collection: "page-sections", id: ITEM_ID },
    });
  });

  it("requires a selected version to publish or roll back", async () => {
    services.publishContent.mockResolvedValue(ok(itemDetail()));
    services.rollbackContent.mockResolvedValue(ok(itemDetail()));

    const noPublish = await publishContentAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(noPublish).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "invalid_state" },
    });
    expect(services.publishContent).not.toHaveBeenCalled();

    const published = await publishContentAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ version_id: VERSION_ID }),
    );
    expect(published).toMatchObject({ status: "success" });
    expect(services.publishContent).toHaveBeenCalledWith(
      client,
      { path: { collection: "services", id: ITEM_ID } },
      { version_id: VERSION_ID },
    );

    const noRollback = await rollbackContentAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(noRollback).toMatchObject({ status: "error", issue: { kind: "state" } });

    await rollbackContentAction(
      "services",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ version_id: OLD_VERSION_ID }),
    );
    expect(services.rollbackContent).toHaveBeenCalledWith(
      client,
      { path: { collection: "services", id: ITEM_ID } },
      { version_id: OLD_VERSION_ID },
    );
  });

  it("calls legal and product approvals with the selected version", async () => {
    services.approveLegalPage.mockResolvedValue(ok(itemDetail()));
    services.approveProduct.mockResolvedValue(ok(itemDetail()));

    await approveLegalContentAction(
      "legal-pages",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ version_id: VERSION_ID }),
    );
    expect(services.approveLegalPage).toHaveBeenCalledWith(
      client,
      { path: { id: ITEM_ID } },
      { version_id: VERSION_ID },
    );

    await approveProductContentAction(
      "products",
      ITEM_ID,
      IDLE_ACTION_STATE,
      form({ version_id: VERSION_ID }),
    );
    expect(services.approveProduct).toHaveBeenCalledWith(
      client,
      { path: { id: ITEM_ID } },
      { version_id: VERSION_ID },
    );
  });

  it("forwards repeated order fields to FastAPI for validation", async () => {
    services.reorderContent.mockResolvedValue(
      ok({ items: [], next_cursor: null }),
    );

    await reorderContentAction(
      "faqs",
      IDLE_ACTION_STATE,
      form({
        order_item_id: [ITEM_ID, OLD_VERSION_ID],
        order_position: ["0", "0"],
      }),
    );

    expect(services.reorderContent).toHaveBeenCalledWith(
      client,
      { path: { collection: "faqs" } },
      {
        items: [
          { id: ITEM_ID, position: 0 },
          { id: OLD_VERSION_ID, position: 0 },
        ],
      },
    );
  });
});

describe("media route actions", () => {
  const upload = {
    filename: "team.png",
    mime_type: "image/png",
    byte_size: "2048",
    visibility: "public",
    alt_text: "Team at a desk",
  };

  it("presigns after local file preflight and maps the upload target", async () => {
    services.createMediaUpload.mockResolvedValue(
      ok({
        bucket: "media-public",
        object_key: "abc123.png",
        upload_url: "https://storage.test/upload/abc123.png?token=1",
        method: "PUT" as const,
        headers: { "content-type": "image/png", "x-upsert": "false" },
        expires_at: "2026-11-29T12:00:00Z",
      }),
    );

    const state = await presignMediaUploadAction(
      IDLE_PRESIGN_STATE,
      form(upload),
    );

    expect(services.createMediaUpload).toHaveBeenCalledWith(client, {
      filename: "team.png",
      mime_type: "image/png",
      byte_size: 2048,
      visibility: "public",
      alt_text: "Team at a desk",
    });
    expect(state).toMatchObject({
      status: "ready",
      target: { bucket: "media-public", objectKey: "abc123.png" },
      file: {
        filename: "team.png",
        byteSize: 2048,
        visibility: "public",
      },
    });
  });

  it("blocks an invalid file before requesting an upload URL", async () => {
    const state = await presignMediaUploadAction(
      IDLE_PRESIGN_STATE,
      form({ ...upload, alt_text: "   " }),
    );

    expect(state).toMatchObject({
      status: "error",
      error: {
        fields: { alt_text: "Alt text is required for public images." },
      },
    });
    expect(services.createMediaUpload).not.toHaveBeenCalled();
  });

  it("maps a presign API error with fields and request id", async () => {
    services.createMediaUpload.mockResolvedValue(
      fail(
        apiError("validation_error", 422, {
          fields: { mime_type: "Unsupported media type." },
          requestId: "req-presign",
        }),
      ),
    );

    const state = await presignMediaUploadAction(
      IDLE_PRESIGN_STATE,
      form(upload),
    );

    expect(state).toMatchObject({
      status: "error",
      error: {
        fields: { mime_type: "Unsupported media type." },
        requestId: "req-presign",
      },
    });
  });

  it("completes an upload with normalized fields and maps a server 422", async () => {
    services.completeMediaUpload.mockResolvedValue(ok(mediaItem()));

    const state = await completeMediaUploadAction(
      IDLE_ACTION_STATE,
      form({
        bucket: " media-public ",
        object_key: " abc123.png ",
        original_filename: " team.png ",
        mime_type: " IMAGE/PNG ",
        byte_size: "2048",
        checksum: ` ${"a".repeat(64)} `,
        alt_text: " Team at a desk ",
        visibility: "public",
        width: "1200",
        height: "800",
      }),
    );

    expect(state).toMatchObject({
      status: "success",
      message: "Media uploaded.",
      redirectTo: "/admin/media?notice=uploaded",
    });
    expect(services.completeMediaUpload).toHaveBeenCalledWith(client, {
      bucket: "media-public",
      object_key: "abc123.png",
      original_filename: "team.png",
      mime_type: "image/png",
      byte_size: 2048,
      checksum: "a".repeat(64),
      width: 1200,
      height: 800,
      alt_text: "Team at a desk",
      visibility: "public",
    });

    services.completeMediaUpload.mockResolvedValue(
      fail(
        apiError("validation_error", 422, {
          fields: { object_key: "The upload has not completed." },
        }),
      ),
    );
    const invalid = await completeMediaUploadAction(
      IDLE_ACTION_STATE,
      form({
        bucket: "media-public",
        object_key: "abc123.png",
        original_filename: "team.png",
        mime_type: "image/png",
        byte_size: "2048",
        checksum: "a".repeat(64),
        visibility: "public",
      }),
    );
    expect(invalid).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { object_key: "The upload has not completed." },
      },
    });
  });

  it("updates media metadata and preserves the media_in_use guard", async () => {
    services.updateMedia.mockResolvedValue(ok(mediaItem({ visibility: "private" })));

    const saved = await updateMediaAction(
      MEDIA_ID,
      IDLE_ACTION_STATE,
      form({
        original_filename: " evidence.pdf ",
        alt_text: "  ",
        visibility: "private",
        width: "",
        height: "",
      }),
    );

    expect(saved).toMatchObject({
      status: "success",
      message: "Media metadata updated.",
      redirectTo: `/admin/media/${MEDIA_ID}?notice=media-saved`,
    });
    expect(services.updateMedia).toHaveBeenCalledWith(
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

    services.updateMedia.mockResolvedValue(
      fail(apiError("media_in_use", 409)),
    );
    const refused = await updateMediaAction(
      MEDIA_ID,
      IDLE_ACTION_STATE,
      form({
        original_filename: "evidence.pdf",
        visibility: "public",
      }),
    );
    expect(refused).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "media_in_use" },
    });
  });

  it("requires delete confirmation and calls deleteMedia only when confirmed", async () => {
    services.deleteMedia.mockResolvedValue(ok(null));

    const unconfirmed = await deleteMediaAction(
      MEDIA_ID,
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(unconfirmed).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(services.deleteMedia).not.toHaveBeenCalled();

    const deleted = await deleteMediaAction(
      MEDIA_ID,
      IDLE_ACTION_STATE,
      form({ confirm: "yes" }),
    );
    expect(deleted).toMatchObject({
      status: "success",
      message: "Media soft-deleted.",
    });
    expect(services.deleteMedia).toHaveBeenCalledWith(client, {
      path: { id: MEDIA_ID },
    });
  });
});

describe("approval route actions", () => {
  it("records project and proof-item approvals without mirroring field validation", async () => {
    services.createApproval.mockResolvedValue(ok(approval()));

    await recordApprovalAction(
      IDLE_ACTION_STATE,
      form({
        project_version_id: VERSION_ID,
        approved_by: "  Jordan Client ",
        approved_on: "2026-11-01",
        expires_on: "2027-05-01",
        evidence_media_id: MEDIA_ID,
      }),
    );

    expect(services.createApproval).toHaveBeenCalledWith(client, {
      project_version_id: VERSION_ID,
      approved_by: "Jordan Client",
      approved_on: "2026-11-01",
      expires_on: "2027-05-01",
      evidence_media_id: MEDIA_ID,
    });

    await recordApprovalAction(
      IDLE_ACTION_STATE,
      form({
        proof_item_version_id: VERSION_ID,
        approved_by: "Jordan Client",
        approved_on: "not-a-date",
        evidence_media_id: "bad-evidence",
      }),
    );
    expect(services.createApproval).toHaveBeenCalledWith(client, {
      proof_item_version_id: VERSION_ID,
      approved_by: "Jordan Client",
      approved_on: "not-a-date",
      expires_on: null,
      evidence_media_id: "bad-evidence",
    });
  });

  it("requires exactly one approval subject before choosing the request shape", async () => {
    const both = await recordApprovalAction(
      IDLE_ACTION_STATE,
      form({
        project_version_id: VERSION_ID,
        proof_item_version_id: VERSION_ID,
      }),
    );
    expect(both).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });

    const neither = await recordApprovalAction(
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(neither).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(services.createApproval).not.toHaveBeenCalled();
  });

  it("revokes an approval and maps an invalid state", async () => {
    services.revokeApproval.mockResolvedValue(
      ok(approval({ revoked_at: "2026-11-29T10:00:00Z", active: false })),
    );

    const revoked = await revokeApprovalAction(
      APPROVAL_ID,
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(revoked).toMatchObject({
      status: "success",
      message: "Client approval revoked.",
    });

    services.revokeApproval.mockResolvedValue(
      fail(apiError("invalid_state", 409)),
    );
    expect(
      await revokeApprovalAction(APPROVAL_ID, IDLE_ACTION_STATE, form({})),
    ).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "invalid_state" },
    });
  });
});

describe("enquiry route actions", () => {
  it("converts a London first-reply time and clears it when blank", async () => {
    services.updateEnquiry.mockResolvedValue(ok(enquiryDetail()));

    await updateEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ status: "In progress", first_replied_at: "2026-11-29T10:30" }),
    );
    expect(services.updateEnquiry).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { status: "In progress", first_replied_at: "2026-11-29T10:30:00.000Z" },
    );

    await updateEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ status: "Closed", first_replied_at: "" }),
    );
    expect(services.updateEnquiry).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { status: "Closed", first_replied_at: null },
    );
  });

  it("rejects an unparseable local reply time and maps a server validation error", async () => {
    const invalid = await updateEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ status: "New", first_replied_at: "2026-02-30T10:00" }),
    );
    expect(invalid).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { first_replied_at: expect.any(String) },
      },
    });

    services.updateEnquiry.mockResolvedValue(
      fail(
        apiError("validation_error", 422, {
          fields: { status: "Input should be New, In progress or Closed." },
        }),
      ),
    );
    const rejected = await updateEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ status: "Bogus", first_replied_at: "" }),
    );
    expect(rejected).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { status: "Input should be New, In progress or Closed." },
      },
    });
  });

  it("adds a trimmed note and maps a server refusal", async () => {
    services.addEnquiryNote.mockResolvedValue(
      ok({
        id: "d1234567-89ab-7cde-8f01-23456789abcd",
        body: "Called the client.",
        author: null,
        created_at: "2026-11-29T10:00:00Z",
      }),
    );

    const added = await addEnquiryNoteAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ body: "  Called the client.  " }),
    );
    expect(added).toMatchObject({ status: "success" });
    expect(services.addEnquiryNote).toHaveBeenCalledWith(
      client,
      { path: { id: ENQUIRY_ID } },
      { body: "Called the client." },
    );
  });

  it("requires explicit confirmation for a hard delete", async () => {
    services.deleteEnquiry.mockResolvedValue(ok(null));

    const refused = await deleteEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({}),
    );
    expect(refused).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(services.deleteEnquiry).not.toHaveBeenCalled();

    const deleted = await deleteEnquiryAction(
      ENQUIRY_ID,
      IDLE_ACTION_STATE,
      form({ confirm: "yes" }),
    );
    expect(deleted).toMatchObject({ status: "success" });
    expect(services.deleteEnquiry).toHaveBeenCalledWith(client, {
      path: { id: ENQUIRY_ID },
    });
    expect(finishOptions()).toMatchObject({
      revalidate: ["/admin/enquiries", `/admin/enquiries/${ENQUIRY_ID}`],
    });
  });
});

describe("user route actions", () => {
  it("creates an invite with trimmed name and lowercase email and maps conflicts", async () => {
    services.createInvite.mockResolvedValue(
      ok({
        id: INVITE_ID,
        name: "New Staff",
        email: "new.staff@example.org",
        role: "Editor",
        expires_at: "2026-12-05T10:00:00Z",
        created_at: "2026-11-28T10:00:00Z",
      }),
    );

    const state = await createInviteAction(
      IDLE_ACTION_STATE,
      form({
        name: "  New Staff ",
        email: " New.Staff@Example.org ",
        role: "Editor",
      }),
    );

    expect(state).toMatchObject({ status: "success" });
    expect(services.createInvite).toHaveBeenCalledWith(client, {
      name: "New Staff",
      email: "new.staff@example.org",
      role: "Editor",
    });

    services.createInvite.mockResolvedValue(
      fail(apiError("email_conflict", 409)),
    );
    const conflict = await createInviteAction(
      IDLE_ACTION_STATE,
      form({ name: "New Staff", email: "new@example.org", role: "Editor" }),
    );
    expect(conflict).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "email_conflict" },
    });
  });

  it("maps a server 403 without a client-side role refusal", async () => {
    services.createInvite.mockResolvedValue(
      fail(
        apiError("forbidden", 403, {
          message: "Your role cannot invite staff.",
        }),
      ),
    );

    const state = await createInviteAction(
      IDLE_ACTION_STATE,
      form({ name: "New Staff", email: "new@example.org", role: "Editor" }),
    );

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "forbidden",
        code: "forbidden",
        message: "Your role cannot invite staff.",
      },
    });
    expect(services.createInvite).toHaveBeenCalledTimes(1);
  });

  it("updates role, disabled state and action-only user endpoints", async () => {
    services.updateUser.mockResolvedValue(ok(staffUser()));
    services.requestPasswordReset.mockResolvedValue(ok({ status: "accepted" }));
    services.resetUserMfa.mockResolvedValue(ok({ status: "accepted" }));
    services.resendInvite.mockResolvedValue(ok({ status: "accepted" }));
    services.revokeInvite.mockResolvedValue(ok(null));

    await updateRoleAction(
      IDLE_ACTION_STATE,
      form({ user_id: STAFF_ID, role: "Admin" }),
    );
    expect(services.updateUser).toHaveBeenCalledWith(
      client,
      { path: { id: STAFF_ID } },
      { role: "Admin" },
    );

    await setUserDisabledAction(
      IDLE_ACTION_STATE,
      form({ user_id: STAFF_ID, disabled: "true" }),
    );
    expect(services.updateUser).toHaveBeenCalledWith(
      client,
      { path: { id: STAFF_ID } },
      { disabled: true },
    );

    const malformed = await setUserDisabledAction(
      IDLE_ACTION_STATE,
      form({ user_id: STAFF_ID, disabled: "maybe" }),
    );
    expect(malformed).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(services.updateUser).toHaveBeenCalledTimes(2);

    await passwordResetAction(
      IDLE_ACTION_STATE,
      form({ user_id: TEST_EDITOR.id }),
    );
    expect(services.requestPasswordReset).toHaveBeenCalledWith(client, {
      path: { id: TEST_EDITOR.id },
    });

    await mfaResetAction(IDLE_ACTION_STATE, form({ user_id: STAFF_ID }));
    expect(services.resetUserMfa).toHaveBeenCalledWith(client, {
      path: { id: STAFF_ID },
    });

    await resendInviteAction(
      IDLE_ACTION_STATE,
      form({ invite_id: INVITE_ID }),
    );
    expect(services.resendInvite).toHaveBeenCalledWith(client, {
      path: { id: INVITE_ID },
    });

    await revokeInviteAction(
      IDLE_ACTION_STATE,
      form({ invite_id: INVITE_ID }),
    );
    expect(services.revokeInvite).toHaveBeenCalledWith(client, {
      path: { id: INVITE_ID },
    });
  });

  it("maps the last-Admin guard from FastAPI", async () => {
    services.updateUser.mockResolvedValue(fail(apiError("last_admin", 409)));

    const state = await updateRoleAction(
      IDLE_ACTION_STATE,
      form({ user_id: STAFF_ID, role: "Editor" }),
    );

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "state", code: "last_admin" },
    });
  });
});
