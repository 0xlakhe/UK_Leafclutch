import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";

type DashboardSummary = components["schemas"]["DashboardSummary"];

/** GET /api/v1/admin/dashboard — role-aware admin dashboard summary. */
export function getDashboard(
  client: ApiClient,
  windowDays?: number,
): Promise<ApiResult<DashboardSummary>> {
  if (windowDays === undefined) {
    return toApiResult(client.GET("/api/v1/admin/dashboard"));
  }

  return toApiResult(
    client.GET("/api/v1/admin/dashboard", {
      params: { query: { window_days: windowDays } },
    }),
  );
}
