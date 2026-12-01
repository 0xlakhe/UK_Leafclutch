import { describe, expect, it } from "vitest";

import { ApiConfigurationError } from "@/lib/api/client";
import { createEnquiryRequest, resolveVisitorIp } from "@/lib/api/enquiry";
import { createEnquiry } from "@/lib/api/services";
import { captureFetch, jsonResponse } from "@/test/http";

const VERSION_ID = "7c1f6b1e-3f0e-4a4f-9a5c-2d8e6b7c0a11";
const SECRET = "bff-test-secret";

const BODY = {
  name: "Alex Example",
  email: "alex@example.test",
  company: null,
  service_id: null,
  message: "We need a new website.",
  consent: true,
  consent_notice_version_id: VERSION_ID,
  source_page: "/#contact",
  honeypot: "",
  turnstile_token: "turnstile-token",
} as const;

function transportHeaders(values: Record<string, string>): Headers {
  return new Headers(values);
}

describe("visitor IP resolution", () => {
  it("uses Cloudflare's transport header and ignores an inbound X-Client-IP", () => {
    const ip = resolveVisitorIp(
      transportHeaders({
        "cf-connecting-ip": "203.0.113.7",
        "x-forwarded-for": "198.51.100.4",
        "x-client-ip": "6.6.6.6",
      }),
    );

    expect(ip).toBe("203.0.113.7");
  });

  it("uses the first valid forwarded hop and then X-Real-IP", () => {
    expect(
      resolveVisitorIp(
        transportHeaders({ "x-forwarded-for": "198.51.100.9, 10.0.0.1" }),
      ),
    ).toBe("198.51.100.9");

    expect(
      resolveVisitorIp(transportHeaders({ "x-real-ip": "2001:db8::5" })),
    ).toBe("2001:db8::5");
  });

  it("falls back to the connection address only when no proxy header is usable", () => {
    expect(resolveVisitorIp(transportHeaders({}), "192.0.2.44")).toBe(
      "192.0.2.44",
    );
  });

  it("returns null rather than inventing an address", () => {
    expect(
      resolveVisitorIp(transportHeaders({ "x-client-ip": "203.0.113.99" })),
    ).toBeNull();
    expect(
      resolveVisitorIp(transportHeaders({ "cf-connecting-ip": "not-an-ip" })),
    ).toBeNull();
    expect(resolveVisitorIp(transportHeaders({}), "not-an-ip")).toBeNull();
  });
});

describe("enquiry client", () => {
  it("sends the BFF secret and the visitor IP on the enquiry call", async () => {
    const capture = captureFetch(() =>
      jsonResponse({ status: "received" }, { status: 201 }),
    );

    const request = createEnquiryRequest({
      origin: "https://api.example.test",
      secret: SECRET,
      visitorIp: "203.0.113.10",
      fetch: capture.fetch,
    });

    const result = await createEnquiry(
      request.client,
      BODY,
      request.headers,
    );

    expect(result.ok).toBe(true);
    expect(capture.requests).toHaveLength(1);
    expect(capture.requests[0]?.headers.get("x-bff-secret")).toBe(SECRET);
    expect(capture.requests[0]?.headers.get("x-client-ip")).toBe(
      "203.0.113.10",
    );
  });

  it("sends the transport IP, not a spoofed inbound X-Client-IP", async () => {
    const capture = captureFetch(() =>
      jsonResponse({ status: "received" }, { status: 201 }),
    );
    const requestHeaders = transportHeaders({
      "cf-connecting-ip": "198.51.100.30",
      "x-client-ip": "6.6.6.6",
    });

    const visitorIp = resolveVisitorIp(requestHeaders);

    expect(visitorIp).not.toBeNull();

    const request = createEnquiryRequest({
      origin: "https://api.example.test",
      secret: SECRET,
      visitorIp: visitorIp ?? "",
      fetch: capture.fetch,
    });

    await createEnquiry(request.client, BODY, request.headers);

    expect(capture.requests[0]?.headers.get("x-client-ip")).toBe(
      "198.51.100.30",
    );
  });

  it("refuses to build a request without a secret or a valid visitor IP", () => {
    expect(() =>
      createEnquiryRequest({ secret: "", visitorIp: "203.0.113.10" }),
    ).toThrow(ApiConfigurationError);

    expect(() =>
      createEnquiryRequest({ secret: SECRET, visitorIp: "not-an-ip" }),
    ).toThrow(ApiConfigurationError);
  });
});
