import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiClient } from "@/lib/api/client";
import { ApiError, type ApiResult } from "@/lib/api/errors";

const mocks = vi.hoisted(() => ({
  beginContentAction: vi.fn(),
  finishAction: vi.fn((state) => state),
}));

vi.mock("./action-guard", () => ({
  beginContentAction: mocks.beginContentAction,
  finishAction: mocks.finishAction,
}));

import {
  accept,
  FormDataReader,
  reject,
  runAdminAction,
  runAdminRequest,
} from "./action-shell";
import { errorState, successState } from "./action-state";

const client = {} as ApiClient;

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data, status: 200, headers: new Headers() };
}

function fail(error: ApiError): ApiResult<never> {
  return { ok: false, error, status: error.status };
}

describe("admin action shell", () => {
  beforeEach(() => {
    mocks.beginContentAction.mockReset();
    mocks.finishAction.mockClear();
    mocks.finishAction.mockImplementation((state) => state);
  });

  it("passes decoded input to the typed service and finishes success once", async () => {
    mocks.beginContentAction.mockResolvedValue({
      ok: true,
      access: { client },
    });
    const execute = vi.fn(async () => ok({ id: "item-1" }));
    const form = new FormData();
    form.set("name", "  Service  ");

    const state = await runAdminAction({
      formData: form,
      decode: (reader: FormDataReader) => accept({ name: reader.text("name") }),
      execute,
      success: (result) => ({
        message: `Saved ${result.id}.`,
        redirectTo: "/admin/content/services/item-1?notice=saved",
        revalidate: ["/admin/content/services"],
      }),
    });

    expect(execute).toHaveBeenCalledWith(client, { name: "Service" });
    expect(state).toEqual(
      successState(
        "Saved item-1.",
        "/admin/content/services/item-1?notice=saved",
      ),
    );
    expect(mocks.finishAction).toHaveBeenCalledWith(state, {
      redirectTo: "/admin/content/services/item-1?notice=saved",
      revalidate: ["/admin/content/services"],
    });
  });

  it("maps FastAPI errors through issueFromError", async () => {
    mocks.beginContentAction.mockResolvedValue({
      ok: true,
      access: { client },
    });

    const state = await runAdminAction({
      formData: new FormData(),
      decode: () => accept(undefined),
      execute: async () =>
        fail(
          new ApiError({
            code: "validation_error",
            status: 422,
            message: "Check the highlighted fields.",
            fields: { "data.title": "Enter a title." },
            requestId: "req-422",
          }),
        ),
      success: () => ({ message: "Saved." }),
    });

    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        code: "validation_error",
        requestId: "req-422",
        fields: { "data.title": "Enter a title." },
      },
    });
  });

  it("lets a route recover a version conflict before finishing", async () => {
    mocks.beginContentAction.mockResolvedValue({
      ok: true,
      access: { client },
    });
    const recovered = errorState({
      kind: "conflict",
      code: "version_conflict",
      message: "Reload before saving again.",
      currentVersionId: "v2",
    });

    const state = await runAdminAction({
      formData: new FormData(),
      decode: () => accept(undefined),
      execute: async () =>
        fail(
          new ApiError({
            code: "version_conflict",
            status: 409,
            message: "Conflict.",
          }),
        ),
      recover: async () => recovered,
      success: () => ({ message: "Saved." }),
    });

    expect(state).toEqual(recovered);
    expect(mocks.finishAction).toHaveBeenCalledWith(recovered);
  });

  it("finishes an invalid decode without calling the service", async () => {
    mocks.beginContentAction.mockResolvedValue({
      ok: true,
      access: { client },
    });
    const execute = vi.fn();

    const state = await runAdminAction({
      formData: new FormData(),
      decode: () => reject("Bad JSON.", { data: "Bad JSON." }),
      execute,
      success: () => ({ message: "Saved." }),
    });

    expect(execute).not.toHaveBeenCalled();
    expect(state).toMatchObject({
      status: "error",
      issue: {
        kind: "validation",
        message: "Bad JSON.",
        fields: { data: "Bad JSON." },
      },
    });
  });

  it("returns the session guard state when the action cannot begin", async () => {
    const denied = errorState({
      kind: "session",
      code: "session_idle",
      message: "Expired.",
      redirectTo: "/auth/session-expired?reason=idle",
    });
    mocks.beginContentAction.mockResolvedValue({ ok: false, state: denied });
    const execute = vi.fn();

    const state = await runAdminAction({
      formData: new FormData(),
      decode: () => accept(undefined),
      execute,
      success: () => ({ message: "Saved." }),
    });

    expect(state).toEqual(denied);
    expect(execute).not.toHaveBeenCalled();
  });

  it("runs a custom request only after the session guard", async () => {
    mocks.beginContentAction.mockResolvedValue({
      ok: true,
      access: { client },
    });
    const execute = vi.fn(async (apiClient: ApiClient) => {
      void apiClient;
      return "ok";
    });

    await expect(
      runAdminRequest(execute, () => "denied"),
    ).resolves.toBe("ok");
    expect(execute).toHaveBeenCalledWith(client);

    const denied = errorState({
      kind: "forbidden",
      code: "csrf_rejected",
      message: "Bad origin.",
    });
    mocks.beginContentAction.mockResolvedValue({ ok: false, state: denied });
    const onDenied = vi.fn(() => "denied");

    await expect(runAdminRequest(execute, onDenied)).resolves.toBe("denied");
    expect(onDenied).toHaveBeenCalledWith(denied);
  });
});
