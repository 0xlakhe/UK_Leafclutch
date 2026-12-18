import { describe, expect, it } from "vitest";

import { createServerClient } from "@/lib/api/server";
import { getDashboard } from "@/lib/api/services";
import { captureFetch, jsonResponse } from "@/test/http";

function summary(windowDays: number) {
  return {
    generated_at: "2026-12-15T12:00:00Z",
    window_days: windowDays,
    content: {
      pipeline: {
        draft: 0,
        in_review: 0,
        unpublished_changes: 0,
        published: 0,
        total: 0,
      },
      by_collection: [],
      review_queue: { total: 0, items: [] },
    },
    approvals: {
      active: 0,
      next_expiry: null,
      expiring: [],
      expiring_window_days: 14,
    },
    media: { total: 0, private: 0 },
    enquiries: null,
    staff: null,
    activity: null,
    recent_activity: null,
  };
}

describe("admin dashboard service", () => {
  it("omits window_days when no window is provided", async () => {
    const { fetch, requests } = captureFetch(() => jsonResponse(summary(30)));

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

    expect(result.data.window_days).toBe(30);
    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/admin/dashboard",
    );
    expect(requests[0]?.headers.get("authorization")).toBe(
      "Bearer test-access-token",
    );
  });

  it("passes window_days as a query parameter when provided", async () => {
    const { fetch, requests } = captureFetch(() => jsonResponse(summary(90)));

    const client = createServerClient({
      origin: "https://api.example.test",
      token: "test-access-token",
      fetch,
    });

    const result = await getDashboard(client, 90);

    expect(result.ok).toBe(true);
    if (!result.ok) {
      return;
    }

    expect(result.data.window_days).toBe(90);
    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/admin/dashboard?window_days=90",
    );
  });
});
