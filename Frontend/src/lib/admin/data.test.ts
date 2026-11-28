import { describe, expect, it } from "vitest";

import { createServerClient } from "@/lib/api/server";
import { captureFetch, jsonResponse } from "@/test/http";
import {
  ITEM_ID,
  VERSION_ID,
  itemDetail,
  itemSummary,
  version,
} from "@/test/admin";
import {
  loadAllContentItems,
  loadContentList,
  loadOrderItems,
  loadPreviewItem,
} from "./data";

function clientWith(respond: Parameters<typeof captureFetch>[0]) {
  const captured = captureFetch(respond);
  const client = createServerClient({
    origin: "https://api.example.test",
    token: "test-access-token",
    fetch: captured.fetch,
  });

  return { client, requests: captured.requests };
}

describe("admin data loaders", () => {
  it("passes status, search, category and cursor to the list endpoint", async () => {
    const { client, requests } = clientWith(() =>
      jsonResponse({ items: [itemSummary()], next_cursor: "next" }),
    );

    const result = await loadContentList(client, "services", {
      status: "draft",
      q: "example",
      categoryId: "31234567-89ab-7cde-8f01-23456789abcd",
      cursor: "cursor-1",
    });

    expect(result.ok).toBe(true);
    expect(requests[0]?.url).toBe(
      "https://api.example.test/api/v1/admin/content/services?limit=20&status=draft&q=example&cursor=cursor-1&category_id=31234567-89ab-7cde-8f01-23456789abcd",
    );
    expect(requests[0]?.headers.get("authorization")).toBe(
      "Bearer test-access-token",
    );
  });

  it("loads every order page and stops on the cursor", async () => {
    let call = 0;
    const { client, requests } = clientWith(() => {
      call += 1;
      return jsonResponse({
        items: [itemSummary({ id: call === 1 ? ITEM_ID : VERSION_ID })],
        next_cursor: call === 1 ? "page-2" : null,
      });
    });

    const items = await loadAllContentItems(client, "faqs");

    expect(items).toHaveLength(2);
    expect(requests).toHaveLength(2);
    expect(requests[1]?.url).toContain("cursor=page-2");
  });

  it("loads readable FAQ labels for the order form", async () => {
    const { client, requests } = clientWith((request) => {
      if (request.url.includes("/api/v1/admin/content/faqs?limit=")) {
        return jsonResponse({
          items: [itemSummary({ collection: "faqs", slug: null })],
          next_cursor: null,
        });
      }

      return jsonResponse(
        itemDetail({
          collection: "faqs",
          slug: null,
          draft: version({
            data: {
              collection: "faqs",
              question: "What is this?",
              answer: "An answer.",
            },
          }),
        }),
      );
    });

    const items = await loadOrderItems(client, "faqs");

    expect(items).toEqual([{ id: ITEM_ID, label: "What is this?" }]);
    expect(requests).toHaveLength(2);
  });

  it("uses the typed preview endpoint for a draft", async () => {
    const { client, requests } = clientWith(() =>
      jsonResponse(itemDetail({ collection: "projects" })),
    );

    const result = await loadPreviewItem(client, "projects", ITEM_ID);

    expect(result.ok).toBe(true);
    expect(requests[0]?.url).toBe(
      `https://api.example.test/api/v1/admin/preview/projects/${ITEM_ID}`,
    );
  });
});
