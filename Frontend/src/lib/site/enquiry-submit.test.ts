import { describe, expect, it } from "vitest";

import { createPublicClient } from "@/lib/api/public";
import {
  INITIAL_ENQUIRY_STATE,
  type EnquiryState,
} from "@/lib/site/enquiry-state";
import {
  submitEnquiry,
  type EnquiryRequestContext,
} from "@/lib/site/enquiry-submit";
import { captureFetch, jsonResponse } from "@/test/http";

const VERSION_ID = "7c1f6b1e-3f0e-4a4f-9a5c-2d8e6b7c0a11";
const SERVICE_ID = "9f2a6c3d-1b4e-4d7a-8c5f-0e3b6a9d2c44";

function formData(overrides: Record<string, string> = {}): FormData {
  const data = new FormData();
  const values: Record<string, string> = {
    name: "Alex Example",
    email: "alex@example.test",
    company: "Example Ltd",
    service_id: "",
    message: "We need a new website.",
    consent: "on",
    consent_notice_version_id: VERSION_ID,
    source_page: "/#contact",
    website: "",
    turnstile_token: "turnstile-token",
    ...overrides,
  };

  for (const [key, value] of Object.entries(values)) {
    data.set(key, value);
  }

  return data;
}

function context(
  respond: (request: Request) => Response | Promise<Response>,
): { context: EnquiryRequestContext; requests: Request[] } {
  const capture = captureFetch(respond);

  return {
    requests: capture.requests,
    context: {
      client: createPublicClient({
        origin: "https://api.example.test",
        fetch: capture.fetch,
      }),
      headers: {
        "X-BFF-Secret": "bff-test-secret",
        "X-Client-IP": "203.0.113.10",
      },
      origin: "https://www.example.test",
      referer: null,
      appUrl: "https://www.example.test",
    },
  };
}

function errorResponse(
  code: string,
  status: number,
  extra: {
    fields?: Record<string, string>;
    details?: Record<string, unknown>;
    headers?: Record<string, string>;
  } = {},
): Response {
  return jsonResponse(
    {
      error: {
        code,
        message: "Request rejected.",
        request_id: "req-test",
        ...(extra.fields ? { fields: extra.fields } : {}),
        ...(extra.details ? { details: extra.details } : {}),
      },
    },
    { status, headers: extra.headers },
  );
}

async function submit(
  respond: (request: Request) => Response | Promise<Response>,
  data: FormData = formData(),
  previous: EnquiryState = INITIAL_ENQUIRY_STATE,
) {
  const setup = context(respond);
  const state = await submitEnquiry(previous, data, setup.context);

  return { state, requests: setup.requests };
}

describe("public enquiry submission", () => {
  it("sends the typed payload and reports 201 as success", async () => {
    const { state, requests } = await submit(() =>
      jsonResponse({ status: "received" }, { status: 201 }),
    );

    expect(state.status).toBe("success");
    expect(requests).toHaveLength(1);
    expect(requests[0]?.method).toBe("POST");
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/public/enquiries",
    );
    expect(requests[0]?.headers.get("authorization")).toBeNull();
    expect(requests[0]?.headers.get("x-bff-secret")).toBe("bff-test-secret");
    expect(requests[0]?.headers.get("x-client-ip")).toBe("203.0.113.10");

    const body = (await requests[0]?.json()) as Record<string, unknown>;
    expect(body).toEqual({
      name: "Alex Example",
      email: "alex@example.test",
      company: "Example Ltd",
      service_id: null,
      message: "We need a new website.",
      consent: true,
      consent_notice_version_id: VERSION_ID,
      source_page: "/#contact",
      honeypot: "",
      turnstile_token: "turnstile-token",
    });
    expect(body).not.toHaveProperty("marketing_opt_in");
    expect(body).not.toHaveProperty("newsletter");
  });

  it("sends a published service id when one is chosen", async () => {
    const { requests } = await submit(
      () => jsonResponse({ status: "received" }, { status: 201 }),
      formData({ service_id: SERVICE_ID }),
    );

    const body = (await requests[0]?.json()) as Record<string, unknown>;
    expect(body.service_id).toBe(SERVICE_ID);
  });

  it("returns validation errors without calling the API", async () => {
    const { state, requests } = await submit(
      () => jsonResponse({ status: "received" }, { status: 201 }),
      formData({
        name: "",
        email: "not-an-email",
        message: "",
        consent: "",
        turnstile_token: "",
      }),
    );

    expect(requests).toHaveLength(0);
    expect(state.status).toBe("error");
    expect(state.kind).toBe("validation");
    expect(state.fieldErrors).toMatchObject({
      name: expect.any(String),
      email: expect.any(String),
      message: expect.any(String),
      consent: expect.any(String),
      turnstile: expect.any(String),
    });
    expect(state.values?.email).toBe("not-an-email");
  });

  it("rejects line breaks and tabs in a name", async () => {
    const { state, requests } = await submit(
      () => jsonResponse({ status: "received" }, { status: 201 }),
      formData({ name: "Alex\nExample" }),
    );

    expect(requests).toHaveLength(0);
    expect(state.fieldErrors?.name).toContain("without line breaks");
  });

  it("stops on a missing consent version before calling the API", async () => {
    const { state, requests } = await submit(
      () => jsonResponse({ status: "received" }, { status: 201 }),
      formData({ consent_notice_version_id: "" }),
    );

    expect(requests).toHaveLength(0);
    expect(state.kind).toBe("privacy");
    expect(state.privacyUnavailable).toBe(true);
    expect(state.message).toContain("privacy notice");
  });

  it("maps 422 field errors back onto the form and keeps values", async () => {
    const { state } = await submit(() =>
      errorResponse("validation_error", 422, {
        fields: {
          email: "Enter a valid email address.",
          service_id: "Choose a published service.",
        },
      }),
    );

    expect(state.status).toBe("error");
    expect(state.kind).toBe("validation");
    expect(state.message).toBe("Check the highlighted fields and try again.");
    expect(state.fieldErrors).toEqual({
      email: "Enter a valid email address.",
      service_id: "Choose a published service.",
    });
    expect(state.values?.name).toBe("Alex Example");
  });

  it("reports the 429 Retry-After wait", async () => {
    const { state } = await submit(() =>
      errorResponse("rate_limited", 429, {
        headers: { "Retry-After": "120" },
      }),
    );

    expect(state.kind).toBe("rate_limited");
    expect(state.retryAfterSeconds).toBe(120);
    expect(state.message).toContain("2 minutes");
  });

  it("reports an unavailable privacy notice", async () => {
    const { state } = await submit(() =>
      errorResponse("privacy_unavailable", 409),
    );

    expect(state.kind).toBe("privacy");
    expect(state.privacyUnavailable).toBe(true);
  });

  it("reports a changed privacy notice with the current version id", async () => {
    const current = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";
    const { state } = await submit(() =>
      errorResponse("privacy_notice_changed", 409, {
        details: { current_version_id: current },
      }),
    );

    expect(state.kind).toBe("privacy");
    expect(state.privacyNoticeChanged).toBe(true);
    expect(state.consentVersionId).toBe(current);
  });

  it("reports a 503 with the backend fallback email", async () => {
    const { state } = await submit(() =>
      errorResponse("dependency_unavailable", 503, {
        details: { fallback_email: "fallback@example.test" },
      }),
    );

    expect(state.kind).toBe("service");
    expect(state.fallbackEmail).toBe("fallback@example.test");
    expect(state.message).toContain("unavailable");
  });

  it("reports a network failure without throwing", async () => {
    const { state } = await submit(() => {
      throw new TypeError("fetch failed");
    });

    expect(state.kind).toBe("service");
    expect(state.message).toContain("could not be sent");
  });

  it("handles a failed Turnstile check", async () => {
    const { state } = await submit(() =>
      errorResponse("turnstile_failed", 400),
    );

    expect(state.kind).toBe("verification");
    expect(state.fieldErrors?.turnstile).toContain("verification");
  });

  it("rejects a cross-origin form post before reading the form", async () => {
    const setup = context(() =>
      jsonResponse({ status: "received" }, { status: 201 }),
    );

    const state = await submitEnquiry(
      INITIAL_ENQUIRY_STATE,
      formData(),
      { ...setup.context, origin: "https://evil.example" },
    );

    expect(state.kind).toBe("configuration");
    expect(setup.requests).toHaveLength(0);
  });

  it("returns the success shape for a filled honeypot without storing it", async () => {
    const { state, requests } = await submit(
      () => jsonResponse({ status: "received" }, { status: 201 }),
      formData({ website: "https://spam.example" }),
    );

    expect(state.status).toBe("success");
    expect(requests).toHaveLength(0);
  });

  it("increments the attempt so the form remounts with returned values", async () => {
    const { state } = await submit(
      () => errorResponse("validation_error", 422, { fields: {} }),
      formData(),
      { ...INITIAL_ENQUIRY_STATE, attempt: 4 },
    );

    expect(state.attempt).toBe(5);
  });
});
