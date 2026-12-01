import { afterEach, describe, expect, it, vi } from "vitest";

const requestHeaders = vi.hoisted(() => ({ current: new Headers() }));

vi.mock("next/headers", () => ({
  headers: async () => requestHeaders.current,
}));

import { INITIAL_ENQUIRY_STATE } from "@/lib/site/enquiry-state";
import { captureFetch, jsonResponse } from "@/test/http";

import { enquiryAction } from "./enquiry-actions";

const APP_URL = "https://www.example.test";
const SECRET = "bff-test-secret";

function formData(): FormData {
  const data = new FormData();
  const values: Record<string, string> = {
    name: "Alex Example",
    email: "alex@example.test",
    company: "Example Ltd",
    service_id: "",
    message: "We need a new website.",
    consent: "on",
    consent_notice_version_id: "7c1f6b1e-3f0e-4a4f-9a5c-2d8e6b7c0a11",
    source_page: "/#contact",
    website: "",
    turnstile_token: "turnstile-token",
  };

  for (const [key, value] of Object.entries(values)) {
    data.set(key, value);
  }

  return data;
}

function configuredEnvironment(): void {
  vi.stubEnv("NEXT_PUBLIC_APP_URL", APP_URL);
  vi.stubEnv("API_ORIGIN", "https://api.example.test");
  vi.stubEnv("BFF_SHARED_SECRET", SECRET);
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("enquiry action", () => {
  it("returns the configuration failure when the transport has no valid IP", async () => {
    configuredEnvironment();
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    requestHeaders.current = new Headers({
      origin: APP_URL,
      "x-client-ip": "203.0.113.99",
    });

    const state = await enquiryAction(INITIAL_ENQUIRY_STATE, formData());

    expect(state.kind).toBe("configuration");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("returns the configuration failure when the BFF secret is missing", async () => {
    vi.stubEnv("NEXT_PUBLIC_APP_URL", APP_URL);
    vi.stubEnv("API_ORIGIN", "https://api.example.test");
    vi.stubEnv("BFF_SHARED_SECRET", "");
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    requestHeaders.current = new Headers({
      origin: APP_URL,
      "cf-connecting-ip": "198.51.100.30",
    });

    const state = await enquiryAction(INITIAL_ENQUIRY_STATE, formData());

    expect(state.kind).toBe("configuration");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("forwards the transport IP and BFF secret, ignoring a spoofed X-Client-IP", async () => {
    configuredEnvironment();
    const capture = captureFetch(() =>
      jsonResponse({ status: "received" }, { status: 201 }),
    );
    vi.stubGlobal("fetch", capture.fetch);
    requestHeaders.current = new Headers({
      origin: APP_URL,
      "cf-connecting-ip": "198.51.100.30",
      "x-client-ip": "6.6.6.6",
    });

    const state = await enquiryAction(INITIAL_ENQUIRY_STATE, formData());

    expect(state.status).toBe("success");
    expect(capture.requests).toHaveLength(1);
    expect(capture.requests[0]?.headers.get("x-bff-secret")).toBe(SECRET);
    expect(capture.requests[0]?.headers.get("x-client-ip")).toBe(
      "198.51.100.30",
    );
  });
});
