import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type Invite = components["schemas"]["Invite"];
type InviteAcceptResponse = components["schemas"]["InviteAcceptResponse"];
type AuthSessionResponse = components["schemas"]["AuthSessionResponse"];
type Accepted = components["schemas"]["Accepted"];
type AuthAuditRequest = components["schemas"]["AuthAuditRequest"];

export type InviteTokenParams = OperationParams<
  "/api/v1/auth/invites/{token}",
  "get"
>;
export type InviteAcceptBody = JsonBody<
  "/api/v1/auth/invites/accept",
  "post"
>;

/** GET /api/v1/auth/invites/{token} — validate an app-managed invite. */
export function getInvite(
  client: ApiClient,
  params: InviteTokenParams,
): Promise<ApiResult<Invite>> {
  return toApiResult(
    client.GET("/api/v1/auth/invites/{token}", { params }),
  );
}

/** POST /api/v1/auth/invites/accept — accept an invite and create the profile. */
export function acceptInvite(
  client: ApiClient,
  body: InviteAcceptBody,
): Promise<ApiResult<InviteAcceptResponse>> {
  return toApiResult(
    client.POST("/api/v1/auth/invites/accept", { body }),
  );
}

/** POST /api/v1/auth/session — register a BFF sign-in and load the profile. */
export function createSession(
  client: ApiClient,
): Promise<ApiResult<AuthSessionResponse>> {
  return toApiResult(client.POST("/api/v1/auth/session"));
}

/** GET /api/v1/auth/me — current staff profile and session summary. */
export function getMe(
  client: ApiClient,
): Promise<ApiResult<AuthSessionResponse>> {
  return toApiResult(client.GET("/api/v1/auth/me"));
}

/** POST /api/v1/auth/audit — record a BFF-only auth event. */
export function auditAuthEvent(
  client: ApiClient,
  body: AuthAuditRequest,
): Promise<ApiResult<Accepted>> {
  return toApiResult(client.POST("/api/v1/auth/audit", { body }));
}
