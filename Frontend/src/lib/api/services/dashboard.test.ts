import { describe, expect, it } from "vitest";

import { createServerClient } from "@/lib/api/server";
import { getDashboard } from "@/lib/api/services";
import { dashboard } from "@/test/admin";
import { captureFetch, jsonResponse } from "@/test/http";

describe("dashboard service", () => {
  it("calls the aggregate endpoint once with the Bearer token", async () => {
    const payload = dashboard({ enquiries: null, staff: null, audit: null });
    const { fetch, requests } = captureFetch(() => jsonResponse(payload));

    const client = createServerClient({
      origin: "https://api.example.test",
      token: "test-access-token",
      fetch,
    });

    const result = await getDashboard(client);

    expect(result.ok).toBe(true);
    if (!result.ok) {
      return;
    }
    expect(result.data.expiry_window_days).toBe(30);
    expect(result.data.content.totals.items).toBe(21);
    expect(result.data.enquiries).toBeNull();
    expect(result.data.staff).toBeNull();
    expect(result.data.audit).toBeNull();
    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/admin/dashboard",
    );
    expect(requests[0]?.headers.get("authorization")).toBe(
      "Bearer test-access-token",
    );
  });

  it("returns an error result instead of throwing on HTTP failure", async () => {
    const { fetch } = captureFetch(
      () =>
        new Response(JSON.stringify({ error: "unavailable" }), {
          status: 503,
          headers: { "content-type": "application/json" },
        }),
    );

    const client = createServerClient({
      origin: "https://api.example.test",
      token: "test-access-token",
      fetch,
    });

    const result = await getDashboard(client);

    expect(result.ok).toBe(false);
  });
});
