import { describe, expect, it } from "vitest";

import { createServerClient } from "@/lib/api/server";
import { getContent } from "@/lib/api/services";
import { captureFetch, jsonResponse } from "@/test/http";

const itemId = "01234567-89ab-7cde-8f01-23456789abcd";

describe("authenticated content service", () => {
  it("injects the Bearer token only through the server client", async () => {
    const { fetch, requests } = captureFetch(() =>
      jsonResponse({
        id: itemId,
        collection: "services",
        draft_state: "draft",
        updated_at: "2026-11-28T12:00:00Z",
        draft: null,
        published: null,
      }),
    );

    const client = createServerClient({
      origin: "https://api.example.test",
      token: "test-access-token",
      fetch,
    });

    const result = await getContent(client, {
      path: { collection: "services", id: itemId },
    });

    expect(result.ok).toBe(true);
    if (!result.ok) {
      return;
    }

    expect(result.data.id).toBe(itemId);
    expect(requests[0]?.url).toBe(
      `https://api.example.test/api/v1/admin/content/services/${itemId}`,
    );
    expect(requests[0]?.headers.get("authorization")).toBe(
      "Bearer test-access-token",
    );
  });

  it("rejects an empty token before making a request", () => {
    expect(() =>
      createServerClient({
        origin: "https://api.example.test",
        token: "   ",
      }),
    ).toThrow(/Bearer token is required/);
  });
});
