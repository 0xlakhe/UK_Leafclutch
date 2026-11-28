import { describe, expect, it } from "vitest";

import { createPublicClient } from "@/lib/api/public";
import { getPublicSite } from "@/lib/api/services";
import { captureFetch, jsonResponse } from "@/test/http";

describe("public content service", () => {
  it("reads the published site without an Authorization header", async () => {
    const { fetch, requests } = captureFetch(() =>
      jsonResponse({
        legal_name: "Leafclutch Ltd",
        contact_email: "hello@example.com",
        working_hours: [],
        footer_links: [],
        legal_pages: [],
      }),
    );

    const client = createPublicClient({
      origin: "https://api.example.test",
      fetch,
    });

    const result = await getPublicSite(client);

    expect(result.ok).toBe(true);
    if (!result.ok) {
      return;
    }

    expect(result.data.legal_name).toBe("Leafclutch Ltd");
    expect(requests).toHaveLength(1);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/public/site",
    );
    expect(requests[0]?.headers.get("authorization")).toBeNull();
  });

  it("returns a normalised 404 for unpublished content", async () => {
    const { fetch } = captureFetch(() =>
      jsonResponse(
        {
          error: {
            code: "not_found",
            message: "Published content was not found.",
            request_id: "req-404",
          },
        },
        { status: 404 },
      ),
    );

    const client = createPublicClient({
      origin: "https://api.example.test",
      fetch,
    });

    const result = await getPublicSite(client);

    expect(result.ok).toBe(false);
    if (result.ok) {
      return;
    }

    expect(result.error.code).toBe("not_found");
    expect(result.error.requestId).toBe("req-404");
  });
});
