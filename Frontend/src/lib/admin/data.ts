import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type { ApiResult } from "@/lib/api/errors";
import {
  getContent,
  getContentVersion,
  getPreview,
  listContent,
  listContentVersions,
} from "@/lib/api/services";
import type { components } from "@/lib/api/schema";
import {
  identityLabel,
  type Collection,
  type ContentItemSummary,
  type ContentOrderOption,
} from "./collections";
import {
  listApiQuery,
  ORDER_PAGE_SIZE,
  type ContentListQuery,
} from "./query";

export type ContentItemList = components["schemas"]["ContentItemList"];
export type ContentVersionList = components["schemas"]["ContentVersionList"];
export type ContentVersion = components["schemas"]["ContentVersion"];
export type ContentItemDetail = components["schemas"]["ContentItemDetail"];

export type CategoryOption = {
  id: string;
  label: string;
};

export function loadContentList(
  client: ApiClient,
  collection: Collection,
  query: ContentListQuery,
): Promise<ApiResult<ContentItemList>> {
  return listContent(client, {
    path: { collection },
    query: listApiQuery(query),
  });
}

/**
 * Category summaries expose the live slug but not the draft name. The slug is
 * a stable, readable label until a typed category picker owns this in F5.
 */
export async function loadCategoryOptions(
  client: ApiClient,
): Promise<CategoryOption[] | null> {
  const result = await listContent(client, {
    path: { collection: "service-categories" },
    query: { limit: ORDER_PAGE_SIZE },
  });

  if (!result.ok) {
    return null;
  }

  return result.data.items.map((item) => ({
    id: item.id,
    label: item.slug ?? item.key ?? item.id,
  }));
}

export async function loadAllContentItems(
  client: ApiClient,
  collection: Collection,
): Promise<ContentItemSummary[] | null> {
  const items: ContentItemSummary[] = [];
  let cursor: string | undefined;
  const seen = new Set<string>();

  for (let page = 0; page < 10; page += 1) {
    const result = await listContent(client, {
      path: { collection },
      query: { limit: ORDER_PAGE_SIZE, ...(cursor ? { cursor } : {}) },
    });

    if (!result.ok) {
      return null;
    }

    items.push(...result.data.items);

    if (!result.data.next_cursor) {
      return items;
    }

    if (seen.has(result.data.next_cursor)) {
      return null;
    }

    seen.add(result.data.next_cursor);
    cursor = result.data.next_cursor;
  }

  // Never offer an order form built from a partial collection.
  return null;
}

function orderLabel(
  collection: Collection,
  summary: ContentItemSummary,
  detail: ContentItemDetail,
): string {
  const data = detail.draft?.data ?? detail.published?.data;

  if (!data) {
    return identityLabel(summary);
  }

  if (collection === "faqs" && "question" in data && data.question) {
    return data.question;
  }

  if (collection === "proof-items" && "payload" in data) {
    const payload = data.payload;

    if (payload && typeof payload === "object") {
      const candidate = payload as Record<string, unknown>;
      const label =
        candidate.label ??
        candidate.value ??
        candidate.quote ??
        candidate.organisation_name;

      if (typeof label === "string" && label) {
        return label;
      }
    }
  }

  return identityLabel(summary);
}

/**
 * Ordering uses readable labels for FAQ questions and proof payloads, which
 * the list summary does not carry. Those two collections need one detail read
 * per item; everything else uses its slug or fixed key directly.
 */
export async function loadOrderItems(
  client: ApiClient,
  collection: Collection,
): Promise<ContentOrderOption[] | null> {
  const summaries = await loadAllContentItems(client, collection);

  if (!summaries) {
    return null;
  }

  if (collection !== "faqs" && collection !== "proof-items") {
    return summaries.map((summary) => ({
      id: summary.id,
      label: identityLabel(summary),
    }));
  }

  const details = await Promise.all(
    summaries.map((summary) =>
      getContent(client, { path: { collection, id: summary.id } }),
    ),
  );

  return summaries.map((summary, index) => {
    const detail = details[index];

    return {
      id: summary.id,
      label:
        detail && detail.ok
          ? orderLabel(collection, summary, detail.data)
          : identityLabel(summary),
    };
  });
}

export function loadContentDetail(
  client: ApiClient,
  collection: Collection,
  id: string,
): Promise<ApiResult<ContentItemDetail>> {
  return getContent(client, { path: { collection, id } });
}

export function loadVersions(
  client: ApiClient,
  collection: Collection,
  id: string,
): Promise<ApiResult<ContentVersionList>> {
  return listContentVersions(client, {
    path: { collection, id },
    query: { limit: ORDER_PAGE_SIZE },
  });
}

export function loadVersion(
  client: ApiClient,
  collection: Collection,
  id: string,
  versionId: string,
): Promise<ApiResult<ContentVersion>> {
  return getContentVersion(client, {
    path: { collection, id, version_id: versionId },
  });
}

export function loadPreviewItem(
  client: ApiClient,
  collection: Collection,
  id: string,
): Promise<ApiResult<ContentItemDetail>> {
  return getPreview(client, { path: { collection, id } });
}
