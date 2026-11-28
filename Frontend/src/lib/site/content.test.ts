import { describe, expect, it } from "vitest";

import { createPublicClient } from "@/lib/api/public";
import {
  loadLanding,
  loadLegalPage,
  loadSiteSettings,
} from "@/lib/site/content";
import { captureFetch, jsonResponse } from "@/test/http";

function clientWith(
  respond: (request: Request) => Response | Promise<Response>,
) {
  const capture = captureFetch(respond);

  return {
    requests: capture.requests,
    client: createPublicClient({
      origin: "https://api.example.test",
      fetch: capture.fetch,
    }),
  };
}

const SITE = {
  legal_name: "Example Trading Ltd",
  country_of_incorporation: "England and Wales",
  geographic_address: "1 Example Street\nLondon\nSW1A 1AA",
  contact_email: "hello@example.test",
  working_hours: [],
  footer_links: [],
  legal_pages: [],
  privacy_notice: null,
  seo_defaults: {},
};

describe("public content loaders", () => {
  it("returns published site settings with no token", async () => {
    const { client, requests } = clientWith(() => jsonResponse(SITE));

    const state = await loadSiteSettings(client);

    expect(state.status).toBe("published");
    if (state.status !== "published") {
      return;
    }

    expect(state.data.legal_name).toBe("Example Trading Ltd");
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/public/site",
    );
    expect(requests[0]?.headers.get("authorization")).toBeNull();
  });

  it("maps an unpublished 404 to an empty state, not an error", async () => {
    const { client } = clientWith(() =>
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

    await expect(loadSiteSettings(client)).resolves.toEqual({
      status: "unpublished",
    });
  });

  it("maps a dependency failure to unavailable", async () => {
    const { client } = clientWith(() =>
      jsonResponse(
        {
          error: {
            code: "dependency_unavailable",
            message: "Try again.",
            request_id: "req-503",
          },
        },
        { status: 503 },
      ),
    );

    await expect(loadLanding(client)).resolves.toEqual({
      status: "unavailable",
    });
  });

  it("maps a network failure to unavailable instead of throwing", async () => {
    const { client } = clientWith(() => {
      throw new TypeError("fetch failed");
    });

    await expect(loadLegalPage(client, "privacy")).resolves.toEqual({
      status: "unavailable",
    });
  });

  it("reads a published legal page for the fixed key", async () => {
    const { client, requests } = clientWith(() =>
      jsonResponse({
        key: "privacy",
        slug: "privacy",
        title: "Privacy notice",
        body: "# Privacy",
        version_number: 2,
        effective_on: "2026-01-01",
      }),
    );

    const state = await loadLegalPage(client, "privacy");

    expect(state.status).toBe("published");
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/public/legal/privacy",
    );
  });

  it("maps an unpublished or unapproved legal page to not found", async () => {
    const { client } = clientWith(() =>
      jsonResponse(
        {
          error: {
            code: "not_found",
            message: "Published content was not found.",
            request_id: "req-legal-404",
          },
        },
        { status: 404 },
      ),
    );

    await expect(loadLegalPage(client, "accessibility")).resolves.toEqual({
      status: "unpublished",
    });
  });
});
