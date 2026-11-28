import "server-only";

import type { ApiFetch } from "@/lib/api/client";
import { createBffClient } from "@/lib/api/bff-audit";
import { createPublicClient } from "@/lib/api/public";
import { createServerClient } from "@/lib/api/server";
import {
  acceptInvite,
  auditAuthEvent,
  createSession,
  getInvite,
  getMe,
} from "@/lib/api/services";
import type { ApiResult } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

export type Invite = components["schemas"]["Invite"];
export type InviteAcceptResponse = components["schemas"]["InviteAcceptResponse"];
export type AuthSessionResponse = components["schemas"]["AuthSessionResponse"];
export type Accepted = components["schemas"]["Accepted"];
export type AuthAuditRequest = components["schemas"]["AuthAuditRequest"];

/**
 * The backend operations the BFF auth flow needs. Each method is the typed
 * service function over a mocked or live `fetch`; none throws for HTTP or
 * network failures.
 */
export type AuthApi = {
  validateInvite(token: string): Promise<ApiResult<Invite>>;
  acceptInvite(body: {
    token: string;
    password: string;
  }): Promise<ApiResult<InviteAcceptResponse>>;
  createSession(token: string): Promise<ApiResult<AuthSessionResponse>>;
  getMe(token: string): Promise<ApiResult<AuthSessionResponse>>;
  audit(body: AuthAuditRequest): Promise<ApiResult<Accepted>>;
};

export type AuthApiOptions = {
  origin?: string;
  auditSecret?: string;
  fetch?: ApiFetch;
};

export function createAuthApi(options: AuthApiOptions = {}): AuthApi {
  const publicClient = createPublicClient({
    origin: options.origin,
    fetch: options.fetch,
  });
  const bffClient = createBffClient({
    origin: options.origin,
    secret: options.auditSecret,
    fetch: options.fetch,
  });

  return {
    validateInvite(token) {
      return getInvite(publicClient, { path: { token } });
    },
    acceptInvite(body) {
      return acceptInvite(publicClient, body);
    },
    createSession(token) {
      return createSession(
        createServerClient({
          origin: options.origin,
          token,
          fetch: options.fetch,
        }),
      );
    },
    getMe(token) {
      return getMe(
        createServerClient({
          origin: options.origin,
          token,
          fetch: options.fetch,
        }),
      );
    },
    audit(body) {
      return auditAuthEvent(bffClient, body);
    },
  };
}
