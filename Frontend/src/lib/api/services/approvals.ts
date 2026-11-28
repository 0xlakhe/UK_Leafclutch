import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type Approval = components["schemas"]["Approval"];
type ApprovalList = components["schemas"]["ApprovalList"];

export type ListApprovalsParams = OperationParams<
  "/api/v1/admin/approvals",
  "get"
>;
export type CreateApprovalBody = JsonBody<"/api/v1/admin/approvals", "post">;
export type RevokeApprovalParams = OperationParams<
  "/api/v1/admin/approvals/{id}/revoke",
  "post"
>;

/** GET /api/v1/admin/approvals — list client proof approvals. */
export function listApprovals(
  client: ApiClient,
  params: ListApprovalsParams,
): Promise<ApiResult<ApprovalList>> {
  return toApiResult(client.GET("/api/v1/admin/approvals", { params }));
}

/** POST /api/v1/admin/approvals — record a client approval. */
export function createApproval(
  client: ApiClient,
  body: CreateApprovalBody,
): Promise<ApiResult<Approval>> {
  return toApiResult(client.POST("/api/v1/admin/approvals", { body }));
}

/** POST /api/v1/admin/approvals/{id}/revoke — revoke an approval. */
export function revokeApproval(
  client: ApiClient,
  params: RevokeApprovalParams,
): Promise<ApiResult<Approval>> {
  return toApiResult(
    client.POST("/api/v1/admin/approvals/{id}/revoke", { params }),
  );
}
