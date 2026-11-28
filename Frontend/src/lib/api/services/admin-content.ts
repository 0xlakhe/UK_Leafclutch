import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type ContentItemList = components["schemas"]["ContentItemList"];
type ContentItemDetail = components["schemas"]["ContentItemDetail"];
type ContentVersion = components["schemas"]["ContentVersion"];
type ContentVersionList = components["schemas"]["ContentVersionList"];

export type ListContentParams = OperationParams<
  "/api/v1/admin/content/{collection}",
  "get"
>;
export type CreateContentParams = OperationParams<
  "/api/v1/admin/content/{collection}",
  "post"
>;
export type CreateContentBody = JsonBody<
  "/api/v1/admin/content/{collection}",
  "post"
>;
export type ReorderContentParams = OperationParams<
  "/api/v1/admin/content/{collection}/order",
  "post"
>;
export type ReorderContentBody = JsonBody<
  "/api/v1/admin/content/{collection}/order",
  "post"
>;
export type ContentItemParams = OperationParams<
  "/api/v1/admin/content/{collection}/{id}",
  "get"
>;
export type SaveContentDraftParams = OperationParams<
  "/api/v1/admin/content/{collection}/{id}/draft",
  "put"
>;
export type SaveContentDraftBody = JsonBody<
  "/api/v1/admin/content/{collection}/{id}/draft",
  "put"
>;
export type ContentActionParams = OperationParams<
  "/api/v1/admin/content/{collection}/{id}/submit",
  "post"
>;
export type PublishContentBody = JsonBody<
  "/api/v1/admin/content/{collection}/{id}/publish",
  "post"
>;
export type RollbackContentBody = JsonBody<
  "/api/v1/admin/content/{collection}/{id}/rollback",
  "post"
>;
export type ListVersionsParams = OperationParams<
  "/api/v1/admin/content/{collection}/{id}/versions",
  "get"
>;
export type ContentVersionParams = OperationParams<
  "/api/v1/admin/content/{collection}/{id}/versions/{version_id}",
  "get"
>;
export type ApproveLegalPageParams = OperationParams<
  "/api/v1/admin/legal-pages/{id}/approve",
  "post"
>;
export type ApproveLegalPageBody = JsonBody<
  "/api/v1/admin/legal-pages/{id}/approve",
  "post"
>;
export type ApproveProductParams = OperationParams<
  "/api/v1/admin/products/{id}/approve",
  "post"
>;
export type ApproveProductBody = JsonBody<
  "/api/v1/admin/products/{id}/approve",
  "post"
>;

/** GET /api/v1/admin/content/{collection} — list content items. */
export function listContent(
  client: ApiClient,
  params: ListContentParams,
): Promise<ApiResult<ContentItemList>> {
  return toApiResult(
    client.GET("/api/v1/admin/content/{collection}", { params }),
  );
}

/** POST /api/v1/admin/content/{collection} — create an identity and its first draft. */
export function createContent(
  client: ApiClient,
  params: CreateContentParams,
  body: CreateContentBody,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}", { params, body }),
  );
}

/** POST /api/v1/admin/content/{collection}/order — publish a collection order. */
export function reorderContent(
  client: ApiClient,
  params: ReorderContentParams,
  body: ReorderContentBody,
): Promise<ApiResult<ContentItemList>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}/order", { params, body }),
  );
}

/** GET /api/v1/admin/content/{collection}/{id} — item with draft, published and version summary. */
export function getContent(
  client: ApiClient,
  params: ContentItemParams,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.GET("/api/v1/admin/content/{collection}/{id}", { params }),
  );
}

/** DELETE /api/v1/admin/content/{collection}/{id} — soft-delete an item. */
export function deleteContent(
  client: ApiClient,
  params: ContentItemParams,
): Promise<ApiResult<null>> {
  return toApiResult<null>(
    client.DELETE("/api/v1/admin/content/{collection}/{id}", { params }),
  );
}

/** PUT /api/v1/admin/content/{collection}/{id}/draft — save an immutable draft. */
export function saveContentDraft(
  client: ApiClient,
  params: SaveContentDraftParams,
  body: SaveContentDraftBody,
): Promise<ApiResult<ContentVersion>> {
  return toApiResult(
    client.PUT("/api/v1/admin/content/{collection}/{id}/draft", {
      params,
      body,
    }),
  );
}

/** POST /api/v1/admin/content/{collection}/{id}/submit — move the draft into review. */
export function submitContent(
  client: ApiClient,
  params: ContentActionParams,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}/{id}/submit", { params }),
  );
}

/** POST /api/v1/admin/content/{collection}/{id}/publish — publish a draft or version. */
export function publishContent(
  client: ApiClient,
  params: ContentActionParams,
  body?: PublishContentBody,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}/{id}/publish", {
      params,
      body,
    }),
  );
}

/** POST /api/v1/admin/content/{collection}/{id}/unpublish — return an item to Draft. */
export function unpublishContent(
  client: ApiClient,
  params: ContentActionParams,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}/{id}/unpublish", {
      params,
    }),
  );
}

/** POST /api/v1/admin/content/{collection}/{id}/rollback — republish an older version. */
export function rollbackContent(
  client: ApiClient,
  params: ContentActionParams,
  body: RollbackContentBody,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/content/{collection}/{id}/rollback", {
      params,
      body,
    }),
  );
}

/** GET /api/v1/admin/content/{collection}/{id}/versions — list immutable versions. */
export function listContentVersions(
  client: ApiClient,
  params: ListVersionsParams,
): Promise<ApiResult<ContentVersionList>> {
  return toApiResult(
    client.GET("/api/v1/admin/content/{collection}/{id}/versions", { params }),
  );
}

/** GET /api/v1/admin/content/{collection}/{id}/versions/{version_id} — read one version. */
export function getContentVersion(
  client: ApiClient,
  params: ContentVersionParams,
): Promise<ApiResult<ContentVersion>> {
  return toApiResult(
    client.GET(
      "/api/v1/admin/content/{collection}/{id}/versions/{version_id}",
      { params },
    ),
  );
}

/** POST /api/v1/admin/legal-pages/{id}/approve — approve a legal version. */
export function approveLegalPage(
  client: ApiClient,
  params: ApproveLegalPageParams,
  body: ApproveLegalPageBody,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/legal-pages/{id}/approve", { params, body }),
  );
}

/** POST /api/v1/admin/products/{id}/approve — record UK product approval. */
export function approveProduct(
  client: ApiClient,
  params: ApproveProductParams,
  body: ApproveProductBody,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.POST("/api/v1/admin/products/{id}/approve", { params, body }),
  );
}
