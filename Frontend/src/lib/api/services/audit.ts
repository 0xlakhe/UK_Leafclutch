import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { OperationParams } from "../types";

type AuditList = components["schemas"]["AuditList"];

export type ListAuditParams = OperationParams<"/api/v1/admin/audit", "get">;

/** GET /api/v1/admin/audit — read the append-only audit log. */
export function listAudit(
  client: ApiClient,
  params: ListAuditParams,
): Promise<ApiResult<AuditList>> {
  return toApiResult(client.GET("/api/v1/admin/audit", { params }));
}
