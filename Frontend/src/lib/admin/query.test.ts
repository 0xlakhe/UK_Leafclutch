import { describe, expect, it } from "vitest";

import { collectionMeta } from "./collections";
import {
  contentListHref,
  listApiQuery,
  nextPageHref,
  parseContentListQuery,
} from "./query";
import { CATEGORY_ID } from "@/test/admin";

describe("content list query", () => {
  it("parses status, search and cursor and ignores malformed values", () => {
    const query = parseContentListQuery(
      {
        status: "in_review",
        q: "  example  ",
        cursor: "cursor-2",
        category_id: "not-a-uuid",
        kind: "logo",
      },
      collectionMeta("services"),
    );

    expect(query).toEqual({
      status: "in_review",
      q: "example",
      cursor: "cursor-2",
    });
  });

  it("keeps category and kind only where the collection supports them", () => {
    expect(
      parseContentListQuery(
        { category_id: CATEGORY_ID },
        collectionMeta("services"),
      ).categoryId,
    ).toBe(CATEGORY_ID);

    expect(
      parseContentListQuery(
        { category_id: CATEGORY_ID },
        collectionMeta("faqs"),
      ).categoryId,
    ).toBeUndefined();

    expect(
      parseContentListQuery(
        { kind: "testimonial" },
        collectionMeta("proof-items"),
      ).kind,
    ).toBe("testimonial");
  });

  it("maps filters to the backend query names and page size", () => {
    expect(
      listApiQuery({
        status: "published",
        q: "example",
        categoryId: CATEGORY_ID,
      }),
    ).toEqual({
      limit: 20,
      status: "published",
      q: "example",
      category_id: CATEGORY_ID,
    });
  });

  it("builds pagination links that keep the filters", () => {
    const query = {
      status: "draft" as const,
      q: "example service",
    };

    expect(nextPageHref("services", query, "next-cursor")).toBe(
      "/admin/content/services?status=draft&q=example+service&cursor=next-cursor",
    );
    expect(contentListHref("services", query)).toBe(
      "/admin/content/services?status=draft&q=example+service",
    );
  });
});
