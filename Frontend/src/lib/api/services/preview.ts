import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { OperationParams } from "../types";

type ContentItemDetail = components["schemas"]["ContentItemDetail"];

export type PreviewParams = OperationParams<
  "/api/v1/admin/preview/{collection}/{id}",
  "get"
>;

/** GET /api/v1/admin/preview/{collection}/{id} — read a draft for authenticated preview. */
export function getPreview(
  client: ApiClient,
  params: PreviewParams,
): Promise<ApiResult<ContentItemDetail>> {
  return toApiResult(
    client.GET("/api/v1/admin/preview/{collection}/{id}", { params }),
  );
}
