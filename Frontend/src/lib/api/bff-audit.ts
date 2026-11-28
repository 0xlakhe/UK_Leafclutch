import "server-only";

import {
  ApiConfigurationError,
  createApiClient,
  noStoreFetch,
  type ApiClient,
  type ApiFetch,
} from "./client";
import type { components } from "./schema";
import { auditAuthEvent } from "./services/auth";

type AuthAuditRequest = components["schemas"]["AuthAuditRequest"];

export type BffClientOptions = {
  origin?: string;
  /** Defaults to BFF_SHARED_SECRET. Never pass this to browser code. */
  secret?: string;
  fetch?: ApiFetch;
};

/**
 * FastAPI's /auth/audit is authenticated with X-BFF-Secret, not a Supabase
 * access token. This client must only be constructed in the Next.js server runtime.
 */
export function createBffClient(options: BffClientOptions = {}): ApiClient {
  const secret = (options.secret ?? process.env.BFF_SHARED_SECRET)?.trim();

  if (!secret) {
    throw new ApiConfigurationError(
      "BFF_SHARED_SECRET is not configured. Set it in the server environment.",
    );
  }

  return createApiClient({
    origin: options.origin,
    headers: { "X-BFF-Secret": secret },
    fetch: options.fetch ?? noStoreFetch,
  });
}

/**
 * Record a failed sign-in, sign-out or self-service password reset performed by the BFF.
 * The caller hashes the email; raw addresses must never reach this helper.
 */
export function recordBffAuthEvent(
  input: AuthAuditRequest,
  options: BffClientOptions = {},
) {
  return auditAuthEvent(createBffClient(options), input);
}
