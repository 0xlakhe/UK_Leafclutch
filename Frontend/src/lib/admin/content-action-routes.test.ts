import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import { ApiError, type ApiResult } from "@/lib/api/errors";
import { IDLE_ACTION_STATE } from "@/lib/admin/action-state";
import {
  CATEGORY_ID,
  ITEM_ID,
  OLD_VERSION_ID,
  VERSION_ID,
  itemDetail,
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

const client = {} as ApiClient;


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

