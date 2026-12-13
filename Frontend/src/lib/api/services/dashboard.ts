import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";

type Dashboard = components["schemas"]["Dashboard"];

/** GET /api/v1/admin/dashboard — read the role-aware dashboard overview. */
export function getDashboard(
  client: ApiClient,
): Promise<ApiResult<Dashboard>> {
  return toApiResult(client.GET("/api/v1/admin/dashboard"));
}
