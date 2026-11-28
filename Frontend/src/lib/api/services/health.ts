import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";

type Health = components["schemas"]["Health"];

/** GET /health — liveness. */
export function getHealth(client: ApiClient): Promise<ApiResult<Health>> {
  return toApiResult(client.GET("/health"));
}

/** GET /health/ready — readiness, including the database. */
export function getReady(client: ApiClient): Promise<ApiResult<Health>> {
  return toApiResult(client.GET("/health/ready"));
}
