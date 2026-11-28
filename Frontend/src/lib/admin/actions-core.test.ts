import { describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { ApiError, type ApiResult } from "@/lib/api/errors";
import {
  handleApproveLegal,
  handleApproveProduct,
  handleCreate,
  handleDelete,
  handlePublish,
  handleReorder,
  handleRollback,
  handleSaveDraft,
  handleSubmit,
  handleUnpublish,
  type ContentActionApi,
} from "./actions-core";
import {
  ITEM_ID,
  OLD_VERSION_ID,
  TEST_ADMIN,
  TEST_EDITOR,
  VERSION_ID,
  itemDetail,
  version,
} from "@/test/admin";

const client = {} as ApiClient;

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data, status: 200, headers: new Headers() };
}

function fail(error: ApiError): ApiResult<never> {
  return { ok: false, error, status: error.status };
}

function fakeApi(overrides: Partial<ContentActionApi> = {}): ContentActionApi {
  return {
    saveDraft: async () => ok(version()),
    submit: async () => ok(itemDetail()),
    publish: async () => ok(itemDetail()),
    unpublish: async () => ok(itemDetail()),
    rollback: async () => ok(itemDetail()),
    remove: async () => ok(null),
    reorder: async () => ok({ items: [], next_cursor: null }),
    create: async () => ok(itemDetail()),
    approveLegal: async () => ok(itemDetail()),
    approveProduct: async () => ok(itemDetail()),
    getContent: async () => ok(itemDetail()),
    ...overrides,
  };
}

const servicePayload = JSON.stringify({
  collection: "services",
  category_id: "31234567-89ab-7cde-8f01-23456789abcd",
  title: "Example service",
  short_description: "A short description.",
});

const base = {
  client,
  collection: "services" as const,
  id: ITEM_ID,
  actorId: TEST_ADMIN.id,
};

const heroPayload: components["schemas"]["PageSectionData"] = {
  collection: "page-sections",
  payload: {
    section_key: "hero",
    headline: "",
    introduction: null,
    primary_action: { label: "Enquire", href: "/#contact" },
    secondary_action: { label: "See work", href: "/#work" },
    media_id: null,
  },
};

const settingsPayload: components["schemas"]["SiteSettingsData"] = {
  collection: "site-settings",
  legal_name: "Example Ltd",
  country_of_incorporation: "United Kingdom",
  geographic_address: "London",
  contact_email: "hello@example.org",
  working_hours: [],
  footer_links: [],
  seo_defaults: {},
};

describe("admin content actions", () => {
  it("saves a draft with both If-Match and expected_version_id", async () => {
    const saveDraft = vi.fn<ContentActionApi["saveDraft"]>(async () =>
      ok(version({ version_number: 4 })),
    );
    const state = await handleSaveDraft({
      ...base,
      role: "Editor",
      api: fakeApi({ saveDraft }),
      payloadText: servicePayload,
      expectedVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "success",
      message: expect.stringContaining("version 4"),
    });
    expect(saveDraft).toHaveBeenCalledWith(
      client,
      {
        path: { collection: "services", id: ITEM_ID },
        header: { "If-Match": VERSION_ID },
      },
      {
        data: JSON.parse(servicePayload),
        expected_version_id: VERSION_ID,
      },
    );
  });

  it("creates version 1 when a first draft is saved without an expected version", async () => {
    const saveDraft = vi.fn<ContentActionApi["saveDraft"]>(async () =>
      ok(version({ id: VERSION_ID, version_number: 1, data: heroPayload })),
    );
    const state = await handleSaveDraft({
      ...base,
      collection: "page-sections",
      role: "Editor",
      api: fakeApi({ saveDraft }),
      payloadText: JSON.stringify(heroPayload),
      expectedVersionId: null,
      identity: { key: "hero", kind: null },
    });

    expect(state).toMatchObject({
      status: "success",
      message: expect.stringContaining("version 1"),
    });
    expect(saveDraft).toHaveBeenCalledWith(
      client,
      { path: { collection: "page-sections", id: ITEM_ID } },
      {
        data: heroPayload,
        expected_version_id: null,
      },
    );
    expect(saveDraft.mock.calls[0]?.[1]).not.toHaveProperty("header");
  });

  it("saves and publishes the site-settings first draft", async () => {
    const saveDraft = vi.fn<ContentActionApi["saveDraft"]>(async () =>
      ok(version({ id: VERSION_ID, version_number: 1, data: settingsPayload })),
    );
    const publish = vi.fn<ContentActionApi["publish"]>(async () =>
      ok(
        itemDetail({
          collection: "site-settings",
          key: "site",
          slug: null,
          draft: version({
            id: VERSION_ID,
            version_number: 1,
            data: settingsPayload,
          }),
          published: version({
            id: VERSION_ID,
            version_number: 1,
            data: settingsPayload,
          }),
          draft_version_id: VERSION_ID,
          published_version_id: VERSION_ID,
        }),
      ),
    );

    const saved = await handleSaveDraft({
      ...base,
      collection: "site-settings",
      role: "Admin",
      api: fakeApi({ saveDraft }),
      payloadText: JSON.stringify(settingsPayload),
      expectedVersionId: null,
    });

    expect(saved).toMatchObject({
      status: "success",
      message: expect.stringContaining("version 1"),
    });
    expect(saveDraft).toHaveBeenCalledWith(
      client,
      { path: { collection: "site-settings", id: ITEM_ID } },
      { data: settingsPayload, expected_version_id: null },
    );

    const published = await handlePublish({
      ...base,
      collection: "site-settings",
      role: "Admin",
      api: fakeApi({ publish }),
      versionId: VERSION_ID,
    });

    expect(published).toMatchObject({ status: "success" });
    expect(publish).toHaveBeenCalledWith(
      client,
      { path: { collection: "site-settings", id: ITEM_ID } },
      { version_id: VERSION_ID },
    );
  });

  it("does not call the API when the local JSON is invalid", async () => {
    const saveDraft = vi.fn<ContentActionApi["saveDraft"]>();
    const state = await handleSaveDraft({
      ...base,
      role: "Editor",
      api: fakeApi({ saveDraft }),
      payloadText: "{ not json",
      expectedVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
    expect(saveDraft).not.toHaveBeenCalled();
  });

  it("surfaces a 409 conflict and reloads the current draft id", async () => {
    const getContent = vi.fn<ContentActionApi["getContent"]>(async () =>
      ok(itemDetail({ draft: version({ id: OLD_VERSION_ID, version_number: 5 }) })),
    );
    const state = await handleSaveDraft({
      ...base,
      role: "Editor",
      api: fakeApi({
        saveDraft: async () =>
          fail(
            new ApiError({
              code: "version_conflict",
              status: 409,
              message: "This item changed.",
              requestId: "req-conflict",
            }),
          ),
        getContent,
      }),
      payloadText: servicePayload,
      expectedVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "conflict",
        currentVersionId: OLD_VERSION_ID,
        requestId: "req-conflict",
      },
    });
    expect(getContent).toHaveBeenCalled();
  });

  it("keeps server 422 field errors", async () => {
    const state = await handleSaveDraft({
      ...base,
      role: "Editor",
      api: fakeApi({
        saveDraft: async () =>
          fail(
            new ApiError({
              code: "validation_error",
              status: 422,
              message: "Check the highlighted fields.",
              fields: { "data.title": "Enter a title." },
            }),
          ),
      }),
      payloadText: servicePayload,
      expectedVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        fields: { "data.title": "Enter a title." },
      },
    });
  });

  it("publishes a chosen version for an Admin and refuses an Editor", async () => {
    const publish = vi.fn<ContentActionApi["publish"]>(async () => ok(itemDetail()));
    const adminState = await handlePublish({
      ...base,
      role: "Admin",
      api: fakeApi({ publish }),
      versionId: VERSION_ID,
    });

    expect(adminState).toMatchObject({ status: "success" });
    expect(publish).toHaveBeenCalledWith(
      client,
      { path: { collection: "services", id: ITEM_ID } },
      { version_id: VERSION_ID },
    );

    const editorPublish = vi.fn<ContentActionApi["publish"]>();
    const editorState = await handlePublish({
      ...base,
      role: "Editor",
      api: fakeApi({ publish: editorPublish }),
      versionId: VERSION_ID,
    });

    expect(editorState).toMatchObject({
      status: "error",
      issue: { kind: "forbidden" },
    });
    expect(editorPublish).not.toHaveBeenCalled();
  });

  it("maps an approval gate refusal without inventing approval", async () => {
    const state = await handlePublish({
      ...base,
      collection: "projects",
      role: "Admin",
      api: fakeApi({
        publish: async () =>
          fail(
            new ApiError({
              code: "approval_required",
              status: 409,
              message: "An approval is required.",
              requestId: "req-approval",
            }),
          ),
      }),
      versionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "error",
      issue: { kind: "approval", code: "approval_required" },
    });
  });

  it("unpublishes and rolls back with the typed endpoints", async () => {
    const unpublish = vi.fn<ContentActionApi["unpublish"]>(async () => ok(itemDetail()));
    const rollback = vi.fn<ContentActionApi["rollback"]>(async () => ok(itemDetail()));

    expect(
      await handleUnpublish({
        ...base,
        role: "Admin",
        api: fakeApi({ unpublish }),
      }),
    ).toMatchObject({ status: "success" });
    expect(unpublish).toHaveBeenCalledWith(client, {
      path: { collection: "services", id: ITEM_ID },
    });

    expect(
      await handleRollback({
        ...base,
        role: "Admin",
        api: fakeApi({ rollback }),
        versionId: OLD_VERSION_ID,
      }),
    ).toMatchObject({ status: "success" });
    expect(rollback).toHaveBeenCalledWith(
      client,
      { path: { collection: "services", id: ITEM_ID } },
      { version_id: OLD_VERSION_ID },
    );
  });

  it("submits the current draft", async () => {
    const submit = vi.fn<ContentActionApi["submit"]>(async () => ok(itemDetail()));
    const state = await handleSubmit({
      ...base,
      role: "Editor",
      api: fakeApi({ submit }),
      draftVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({ status: "success" });
    expect(submit).toHaveBeenCalledWith(client, {
      path: { collection: "services", id: ITEM_ID },
    });
  });

  it("refuses delete and reorder for fixed collections before the API", async () => {
    const remove = vi.fn<ContentActionApi["remove"]>();
    const reorder = vi.fn<ContentActionApi["reorder"]>();

    expect(
      await handleDelete({
        client,
        api: fakeApi({ remove }),
        role: "Admin",
        actorId: TEST_ADMIN.id,
        collection: "page-sections",
        id: ITEM_ID,
      }),
    ).toMatchObject({ status: "error", issue: { kind: "state" } });
    expect(remove).not.toHaveBeenCalled();

    expect(
      await handleReorder({
        client,
        api: fakeApi({ reorder }),
        role: "Admin",
        collection: "legal-pages",
        items: [{ id: ITEM_ID, position: 0 }],
      }),
    ).toMatchObject({ status: "error", issue: { kind: "state" } });
    expect(reorder).not.toHaveBeenCalled();
  });

  it("builds an order payload and keeps duplicate positions invalid", async () => {
    const reorder = vi.fn<ContentActionApi["reorder"]>(async () =>
      ok({ items: [], next_cursor: null }),
    );
    const state = await handleReorder({
      client,
      api: fakeApi({ reorder }),
      role: "Admin",
      collection: "faqs",
      items: [
        { id: ITEM_ID, position: 0 },
        { id: OLD_VERSION_ID, position: 1 },
      ],
    });

    expect(state).toMatchObject({ status: "success" });
    expect(reorder).toHaveBeenCalledWith(
      client,
      { path: { collection: "faqs" } },
      {
        items: [
          { id: ITEM_ID, position: 0 },
          { id: OLD_VERSION_ID, position: 1 },
        ],
      },
    );

    const duplicate = await handleReorder({
      client,
      api: fakeApi({ reorder }),
      role: "Admin",
      collection: "faqs",
      items: [
        { id: ITEM_ID, position: 0 },
        { id: OLD_VERSION_ID, position: 0 },
      ],
    });

    expect(duplicate).toMatchObject({
      status: "error",
      issue: { kind: "validation" },
    });
  });

  it("calls legal approval with the current draft and refuses an Editor", async () => {
    const approveLegal = vi.fn<ContentActionApi["approveLegal"]>(async () =>
      ok(itemDetail()),
    );
    const adminState = await handleApproveLegal({
      ...base,
      collection: "legal-pages",
      role: "Admin",
      api: fakeApi({ approveLegal }),
      draftVersionId: VERSION_ID,
    });

    expect(adminState).toMatchObject({ status: "success" });
    expect(approveLegal).toHaveBeenCalledWith(
      client,
      { path: { id: ITEM_ID } },
      { version_id: VERSION_ID },
    );

    const editorApprove = vi.fn<ContentActionApi["approveLegal"]>();
    expect(
      await handleApproveLegal({
        ...base,
        collection: "legal-pages",
        role: "Editor",
        api: fakeApi({ approveLegal: editorApprove }),
        draftVersionId: VERSION_ID,
      }),
    ).toMatchObject({ status: "error", issue: { kind: "forbidden" } });
    expect(editorApprove).not.toHaveBeenCalled();
  });

  it("calls product approval with the current draft", async () => {
    const approveProduct = vi.fn<ContentActionApi["approveProduct"]>(async () =>
      ok(itemDetail()),
    );
    const state = await handleApproveProduct({
      ...base,
      collection: "products",
      role: "Admin",
      api: fakeApi({ approveProduct }),
      draftVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({ status: "success" });
    expect(approveProduct).toHaveBeenCalledWith(
      client,
      { path: { id: ITEM_ID } },
      { version_id: VERSION_ID },
    );
  });

  it("creates a mutable identity and redirects into its editor", async () => {
    const create = vi.fn<ContentActionApi["create"]>(async () => ok(itemDetail()));
    const state = await handleCreate({
      client,
      api: fakeApi({ create }),
      role: "Editor",
      collection: "faqs",
      payloadText: JSON.stringify({
        collection: "faqs",
        question: "A question?",
        answer: "An answer.",
      }),
    });

    expect(state).toMatchObject({
      status: "success",
      redirectTo: `/admin/content/faqs/${ITEM_ID}?notice=created`,
    });
    expect(create).toHaveBeenCalledWith(
      client,
      { path: { collection: "faqs" } },
      {
        slug: null,
        key: null,
        kind: null,
        data: {
          collection: "faqs",
          question: "A question?",
          answer: "An answer.",
        },
      },
    );

    expect(
      await handleCreate({
        client,
        api: fakeApi({ create }),
        role: "Editor",
        collection: "page-sections",
        payloadText: "{}",
      }),
    ).toMatchObject({ status: "error", issue: { kind: "validation" } });
  });

  it("lets an Editor save the site-settings draft under the generic contract", async () => {
    const saveDraft = vi.fn<ContentActionApi["saveDraft"]>(async () =>
      ok(version({ version_number: 5 })),
    );
    const state = await handleSaveDraft({
      client,
      api: fakeApi({ saveDraft }),
      role: "Editor",
      actorId: TEST_EDITOR.id,
      collection: "site-settings",
      id: ITEM_ID,
      payloadText: JSON.stringify({
        collection: "site-settings",
        legal_name: "Example Ltd",
        country_of_incorporation: "United Kingdom",
        geographic_address: "London",
        contact_email: "hello@example.org",
        working_hours: [],
        footer_links: [],
        seo_defaults: {},
      }),
      expectedVersionId: VERSION_ID,
    });

    expect(state).toMatchObject({
      status: "success",
      message: expect.stringContaining("version 5"),
    });
    expect(saveDraft).toHaveBeenCalled();
  });
});
