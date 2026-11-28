import "server-only";

import {
  ApiConfigurationError,
  createApiClient,
  noStoreFetch,
  type ApiClient,
  type ApiClientOptions,
} from "./client";

export type ServerClientOptions = Omit<ApiClientOptions, "token"> & {
  /** Supabase access token supplied by the BFF. Never read this from browser state. */
  token: string;
};

/**
 * Authenticated FastAPI client for server-side BFF and React Server Component code.
 * A token is always required; this module must not be imported by client components.
 */
export function createServerClient(options: ServerClientOptions): ApiClient {
  const token = options.token?.trim();

  if (!token) {
    throw new ApiConfigurationError(
      "A staff Bearer token is required for an authenticated API client.",
    );
  }

  return createApiClient({
    origin: options.origin,
    headers: options.headers,
    fetch: options.fetch ?? noStoreFetch,
    token,
  });
}
