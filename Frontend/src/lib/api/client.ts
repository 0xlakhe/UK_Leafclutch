import "server-only";

import createClient, { type Client } from "openapi-fetch";

import type { paths } from "./schema";

export type ApiClient = Client<paths>;
export type ApiFetch = (input: Request) => Promise<Response>;

export type ApiClientOptions = {
  /** Defaults to API_ORIGIN. */
  origin?: string;
  /** Inject only from server-side code that holds a verified Supabase access token. */
  token?: string;
  headers?: Record<string, string>;
  /** Test seam; production callers use global fetch with no-store. */
  fetch?: ApiFetch;
};

export class ApiConfigurationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ApiConfigurationError";
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

export function resolveApiOrigin(origin?: string): string {
  const value = (origin ?? process.env.API_ORIGIN)?.trim();

  if (!value) {
    throw new ApiConfigurationError(
      "API_ORIGIN is not configured. Set it in the server environment.",
    );
  }

  let url: URL;

  try {
    url = new URL(value);
  } catch {
    throw new ApiConfigurationError(
      "API_ORIGIN must be an absolute http(s) URL.",
    );
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new ApiConfigurationError(
      "API_ORIGIN must be an absolute http(s) URL.",
    );
  }

  return value.replace(/\/+$/, "");
}

/** Prevents Next.js from caching authenticated or health reads. */
export const noStoreFetch: ApiFetch = (input) =>
  fetch(input, { cache: "no-store" });

export function createApiClient(options: ApiClientOptions = {}): ApiClient {
  const headers = new Headers(options.headers);

  if (options.token) {
    headers.set("Authorization", `Bearer ${options.token}`);
  }

  return createClient<paths>({
    baseUrl: resolveApiOrigin(options.origin),
    headers,
    fetch: options.fetch ?? noStoreFetch,
  });
}
