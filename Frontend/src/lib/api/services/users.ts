import type { ApiClient } from "../client";
import { toApiResult, type ApiResult } from "../errors";
import type { components } from "../schema";
import type { JsonBody, OperationParams } from "../types";

type Accepted = components["schemas"]["Accepted"];
type AdminUser = components["schemas"]["AdminUser"];
type AdminUserList = components["schemas"]["AdminUserList"];
type Invite = components["schemas"]["Invite"];
type InviteList = components["schemas"]["InviteList"];

export type ListUsersParams = OperationParams<"/api/v1/admin/users", "get">;
export type ListInvitesParams = OperationParams<
  "/api/v1/admin/users/invites",
  "get"
>;
export type CreateInviteBody = JsonBody<
  "/api/v1/admin/users/invites",
  "post"
>;
export type InviteIdParams = OperationParams<
  "/api/v1/admin/users/invites/{id}",
  "delete"
>;
export type UserParams = OperationParams<"/api/v1/admin/users/{id}", "get">;
export type UpdateUserBody = JsonBody<"/api/v1/admin/users/{id}", "patch">;
export type UserActionParams = OperationParams<
  "/api/v1/admin/users/{id}/password-reset",
  "post"
>;

/** GET /api/v1/admin/users — list staff users. */
export function listUsers(
  client: ApiClient,
  params: ListUsersParams,
): Promise<ApiResult<AdminUserList>> {
  return toApiResult(client.GET("/api/v1/admin/users", { params }));
}

/** GET /api/v1/admin/users/invites — list app-managed staff invites. */
export function listInvites(
  client: ApiClient,
  params: ListInvitesParams,
): Promise<ApiResult<InviteList>> {
  return toApiResult(client.GET("/api/v1/admin/users/invites", { params }));
}

/** POST /api/v1/admin/users/invites — invite a staff member. */
export function createInvite(
  client: ApiClient,
  body: CreateInviteBody,
): Promise<ApiResult<Invite>> {
  return toApiResult(client.POST("/api/v1/admin/users/invites", { body }));
}

/** POST /api/v1/admin/users/invites/{id}/resend — resend an invite. */
export function resendInvite(
  client: ApiClient,
  params: InviteIdParams,
): Promise<ApiResult<Accepted>> {
  return toApiResult(
    client.POST("/api/v1/admin/users/invites/{id}/resend", { params }),
  );
}

/** DELETE /api/v1/admin/users/invites/{id} — revoke an unaccepted invite. */
export function revokeInvite(
  client: ApiClient,
  params: InviteIdParams,
): Promise<ApiResult<null>> {
  return toApiResult<null>(
    client.DELETE("/api/v1/admin/users/invites/{id}", { params }),
  );
}

/** GET /api/v1/admin/users/{id} — read a staff user. */
export function getUser(
  client: ApiClient,
  params: UserParams,
): Promise<ApiResult<AdminUser>> {
  return toApiResult(client.GET("/api/v1/admin/users/{id}", { params }));
}

/** PATCH /api/v1/admin/users/{id} — change display name, role or disable a user. */
export function updateUser(
  client: ApiClient,
  params: UserParams,
  body: UpdateUserBody,
): Promise<ApiResult<AdminUser>> {
  return toApiResult(
    client.PATCH("/api/v1/admin/users/{id}", { params, body }),
  );
}

/** POST /api/v1/admin/users/{id}/password-reset — send a reset email. */
export function requestPasswordReset(
  client: ApiClient,
  params: UserActionParams,
): Promise<ApiResult<Accepted>> {
  return toApiResult(
    client.POST("/api/v1/admin/users/{id}/password-reset", { params }),
  );
}

/** POST /api/v1/admin/users/{id}/mfa/reset — remove every TOTP factor. */
export function resetUserMfa(
  client: ApiClient,
  params: UserActionParams,
): Promise<ApiResult<Accepted>> {
  return toApiResult(
    client.POST("/api/v1/admin/users/{id}/mfa/reset", { params }),
  );
}
