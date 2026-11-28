import { describe, expect, it } from "vitest";

import { jsonResponse } from "@/test/http";

import { ApiError, toApiResult } from "./errors";

describe("toApiResult", () => {
  it("normalises the backend validation envelope", async () => {
    const envelope = {
      error: {
        code: "validation_error",
        message: "Check the highlighted fields.",
        fields: { email: "Enter a valid email address." },
        request_id: "req-body",
      },
    };
    const response = jsonResponse(envelope, { status: 422 });

    const result = await toApiResult(
      Promise.resolve({ error: envelope, response }),
    );

    expect(result.ok).toBe(false);
    if (result.ok) {
      return;
    }

    expect(result.status).toBe(422);
    expect(result.error).toBeInstanceOf(ApiError);
    expect(result.error.code).toBe("validation_error");
    expect(result.error.status).toBe(422);
    expect(result.error.requestId).toBe("req-body");
    expect(result.error.fields).toEqual({
      email: "Enter a valid email address.",
    });
  });

  it("falls back to the request id header and a stable 5xx code", async () => {
    const response = new Response("upstream exploded", {
      status: 502,
      headers: { "x-request-id": "req-header" },
    });

    const result = await toApiResult(Promise.resolve({ error: "upstream exploded", response }));

    expect(result.ok).toBe(false);
    if (result.ok) {
      return;
    }

    expect(result.error.code).toBe("dependency_unavailable");
    expect(result.error.status).toBe(502);
    expect(result.error.requestId).toBe("req-header");
    expect(result.error.message).toContain("server error");
  });

  it("retains Retry-After on a rate-limited response", async () => {
    const envelope = {
      error: {
        code: "rate_limited",
        message: "Try again shortly.",
        request_id: "req-rate",
      },
    };
    const response = jsonResponse(envelope, {
      status: 429,
      headers: { "Retry-After": "90" },
    });

    const result = await toApiResult(
      Promise.resolve({ error: envelope, response }),
    );

    expect(result.ok).toBe(false);
    if (result.ok) {
      return;
    }

    expect(result.error.code).toBe("rate_limited");
    expect(result.error.retryAfterSeconds).toBe(90);
  });

  it("normalises a network failure without a response", async () => {
    const result = await toApiResult<unknown>(
      Promise.reject(new TypeError("fetch failed")),
    );

    expect(result.ok).toBe(false);
    if (result.ok) {
      return;
    }

    expect(result.error).toBeInstanceOf(ApiError);
    expect(result.error.code).toBe("network_error");
    expect(result.error.status).toBeNull();
    expect(result.status).toBeNull();
  });

  it("returns a typed success with response metadata", async () => {
    const response = jsonResponse(
      { status: "ok" },
      { status: 200, headers: { ETag: '"health-1"' } },
    );

    const result = await toApiResult(
      Promise.resolve({ data: { status: "ok" as const }, response }),
    );

    expect(result.ok).toBe(true);
    if (!result.ok) {
      return;
    }

    expect(result.data).toEqual({ status: "ok" });
    expect(result.status).toBe(200);
    expect(result.headers.get("etag")).toBe('"health-1"');
  });
});
