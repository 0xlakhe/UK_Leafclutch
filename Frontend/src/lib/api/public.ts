import "server-only";

import {
  createApiClient,
  noStoreFetch,
  type ApiClient,
  type ApiClientOptions,
  type ApiFetch,
} from "./client";

export type PublicClientOptions = {
  origin?: string;
  fetch?: ApiFetch;
};

/**
 * Unauthenticated client for /health, public content and the public enquiry form.
 * It never attaches a Bearer token and is only used from server code.
 */
export function createPublicClient(options: PublicClientOptions = {}): ApiClient {
  const config: ApiClientOptions = {
    origin: options.origin,
    fetch: options.fetch ?? noStoreFetch,
  };

  return createApiClient(config);
}
