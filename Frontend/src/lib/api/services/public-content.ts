import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { OperationParams } from "../types";

type SiteSettingsPublic = components["schemas"]["SiteSettingsPublic"];
type Landing = components["schemas"]["Landing"];
type LegalPage = components["schemas"]["LegalPage"];

export type LegalPageKey = OperationParams<
  "/api/v1/public/legal/{key}",
  "get"
>["path"]["key"];

/** GET /api/v1/public/site — published layout, contact, legal and SEO defaults. */
export function getPublicSite(
  client: ApiClient,
): Promise<ApiResult<SiteSettingsPublic>> {
  return toApiResult(client.GET("/api/v1/public/site"));
}

/** GET /api/v1/public/landing — published landing page content. */
export function getPublicLanding(
  client: ApiClient,
): Promise<ApiResult<Landing>> {
  return toApiResult(client.GET("/api/v1/public/landing"));
}

/** GET /api/v1/public/legal/{key} — one published, approved legal page. */
export function getPublicLegalPage(
  client: ApiClient,
  key: LegalPageKey,
): Promise<ApiResult<LegalPage>> {
  return toApiResult(
    client.GET("/api/v1/public/legal/{key}", {
      params: { path: { key } },
    }),
  );
}
