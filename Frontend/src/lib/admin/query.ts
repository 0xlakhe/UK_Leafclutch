import {
  CONTENT_FILTER_STATUSES,
  PROOF_KINDS,
  isContentFilterStatus,
  isProofKind,
  type Collection,
  type CollectionMeta,
  type ContentFilterStatus,
  type ProofKind,
} from "./collections";

export const CONTENT_PAGE_SIZE = 20;
export const ORDER_PAGE_SIZE = 100;

export type ContentListQuery = {
  status?: ContentFilterStatus;
  q?: string;
  cursor?: string;
  categoryId?: string;
  kind?: ProofKind;
};

export type SearchParamsInput = Record<
  string,
  string | string[] | undefined
>;

export type ContentListApiQuery = {
  cursor?: string;
  limit: number;
  status?: ContentFilterStatus;
  q?: string;
  category_id?: string;
  kind?: ProofKind;
};

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

/**
 * Normalise untrusted URL parameters. Unknown or malformed filters are ignored
 * so a stale link cannot turn the page into an error; the backend still checks
 * every value it receives.
 */
export function parseContentListQuery(
  input: SearchParamsInput,
  meta: CollectionMeta,
): ContentListQuery {
  const status = first(input.status);
  const q = first(input.q)?.trim();
  const cursor = first(input.cursor)?.trim();
  const category = first(input.category_id)?.trim();
  const kind = first(input.kind);

  const query: ContentListQuery = {};

  if (status && isContentFilterStatus(status)) {
    query.status = status;
  }

  if (q) {
    query.q = q.slice(0, 160);
  }

  if (cursor) {
    query.cursor = cursor.slice(0, 512);
  }

  if (meta.categoryField && category && isUuid(category)) {
    query.categoryId = category;
  }

  if (meta.collection === "proof-items" && kind && isProofKind(kind)) {
    query.kind = kind;
  }

  return query;
}

export function listApiQuery(
  query: ContentListQuery,
  limit = CONTENT_PAGE_SIZE,
): ContentListApiQuery {
  return {
    limit,
    ...(query.status ? { status: query.status } : {}),
    ...(query.q ? { q: query.q } : {}),
    ...(query.cursor ? { cursor: query.cursor } : {}),
    ...(query.categoryId ? { category_id: query.categoryId } : {}),
    ...(query.kind ? { kind: query.kind } : {}),
  };
}

export function contentListHref(
  collection: Collection,
  query: ContentListQuery,
  overrides: Partial<ContentListQuery> = {},
): string {
  const merged = { ...query, ...overrides };
  const params = new URLSearchParams();

  if (merged.status) {
    params.set("status", merged.status);
  }

  if (merged.q) {
    params.set("q", merged.q);
  }

  if (merged.cursor) {
    params.set("cursor", merged.cursor);
  }

  if (merged.categoryId) {
    params.set("category_id", merged.categoryId);
  }

  if (merged.kind) {
    params.set("kind", merged.kind);
  }

  const suffix = params.toString();

  return `/admin/content/${collection}${suffix ? `?${suffix}` : ""}`;
}

export function nextPageHref(
  collection: Collection,
  query: ContentListQuery,
  nextCursor: string,
): string {
  return contentListHref(collection, query, { cursor: nextCursor });
}

export function firstPageHref(
  collection: Collection,
  query: ContentListQuery,
): string {
  return contentListHref(collection, query, { cursor: undefined });
}

export function hasFilters(query: ContentListQuery): boolean {
  return Boolean(
    query.status || query.q || query.categoryId || query.kind,
  );
}

export function isFilterStatus(value: string): value is ContentFilterStatus {
  return (CONTENT_FILTER_STATUSES as readonly string[]).includes(value);
}

export function isKind(value: string): value is ProofKind {
  return (PROOF_KINDS as readonly string[]).includes(value);
}
