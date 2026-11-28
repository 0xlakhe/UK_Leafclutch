import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type Media = components["schemas"]["Media"];
type MediaList = components["schemas"]["MediaList"];
type MediaUploadResponse = components["schemas"]["MediaUploadResponse"];
type SignedUrl = components["schemas"]["SignedUrl"];

export type CreateMediaUploadBody = JsonBody<
  "/api/v1/admin/media/uploads",
  "post"
>;
export type ListMediaParams = OperationParams<"/api/v1/admin/media", "get">;
export type CompleteMediaUploadBody = JsonBody<"/api/v1/admin/media", "post">;
export type MediaParams = OperationParams<"/api/v1/admin/media/{id}", "get">;
export type UpdateMediaBody = JsonBody<"/api/v1/admin/media/{id}", "patch">;
export type MediaSignedUrlParams = OperationParams<
  "/api/v1/admin/media/{id}/signed-url",
  "get"
>;

/** POST /api/v1/admin/media/uploads — create a short-lived direct upload. */
export function createMediaUpload(
  client: ApiClient,
  body: CreateMediaUploadBody,
): Promise<ApiResult<MediaUploadResponse>> {
  return toApiResult(client.POST("/api/v1/admin/media/uploads", { body }));
}

/** GET /api/v1/admin/media — list media. */
export function listMedia(
  client: ApiClient,
  params: ListMediaParams,
): Promise<ApiResult<MediaList>> {
  return toApiResult(client.GET("/api/v1/admin/media", { params }));
}

/** POST /api/v1/admin/media — complete an upload with metadata. */
export function completeMediaUpload(
  client: ApiClient,
  body: CompleteMediaUploadBody,
): Promise<ApiResult<Media>> {
  return toApiResult(client.POST("/api/v1/admin/media", { body }));
}

/** GET /api/v1/admin/media/{id} — read one media record. */
export function getMedia(
  client: ApiClient,
  params: MediaParams,
): Promise<ApiResult<Media>> {
  return toApiResult(client.GET("/api/v1/admin/media/{id}", { params }));
}

/** PATCH /api/v1/admin/media/{id} — update alt text or visibility. */
export function updateMedia(
  client: ApiClient,
  params: MediaParams,
  body: UpdateMediaBody,
): Promise<ApiResult<Media>> {
  return toApiResult(
    client.PATCH("/api/v1/admin/media/{id}", { params, body }),
  );
}

/** DELETE /api/v1/admin/media/{id} — soft-delete media. */
export function deleteMedia(
  client: ApiClient,
  params: MediaParams,
): Promise<ApiResult<null>> {
  return toApiResult<null>(
    client.DELETE("/api/v1/admin/media/{id}", { params }),
  );
}

/** GET /api/v1/admin/media/{id}/signed-url — short-lived signed URL. */
export function getMediaSignedUrl(
  client: ApiClient,
  params: MediaSignedUrlParams,
): Promise<ApiResult<SignedUrl>> {
  return toApiResult(
    client.GET("/api/v1/admin/media/{id}/signed-url", { params }),
  );
}
