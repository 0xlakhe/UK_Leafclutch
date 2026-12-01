import "server-only";

import { isIP } from "node:net";

import { firstForwardedIp } from "@/lib/auth/request-ip";

import {
  ApiConfigurationError,
  createApiClient,
  noStoreFetch,
  type ApiClient,
  type ApiFetch,
} from "./client";
import type { EnquiryRequestHeaders } from "./services/public-enquiries";

export type EnquiryClientOptions = {
  /** Bare IPv4/IPv6 address resolved from the transport, never from a browser header. */
  visitorIp: string;
  origin?: string;
  /** Defaults to BFF_SHARED_SECRET. Never pass this to browser code. */
  secret?: string;
  fetch?: ApiFetch;
};

export type EnquiryRequest = {
  client: ApiClient;
  headers: EnquiryRequestHeaders;
};

/**
 * The visitor IP for the enquiry limiter, taken from the transport hop.
 *
 * Cloudflare's `cf-connecting-ip` wins. Otherwise the first valid hop in
 * `x-forwarded-for`/`x-real-ip` is used, then the connection address when the
 * caller has one. A browser-supplied `X-Client-IP` is never read. A present but
 * invalid Cloudflare value fails closed instead of falling back to a
 * browser-influenced header. When no valid address exists this returns null so
 * the caller fails closed rather than sending a junk header.
 */
export function resolveVisitorIp(
  requestHeaders: Headers,
  peerAddress?: string | null,
): string | null {
  const cloudflare = (requestHeaders.get("cf-connecting-ip") ?? "").trim();

  if (cloudflare) {
    return isIP(cloudflare) ? cloudflare : null;
  }

  const forwarded =
    firstForwardedIp(requestHeaders.get("x-forwarded-for")) ??
    firstForwardedIp(requestHeaders.get("x-real-ip"));

  if (forwarded) {
    return forwarded;
  }

  const peer = (peerAddress ?? "").trim();

  return peer && isIP(peer) ? peer : null;
}

/**
 * Client and headers for `POST /public/enquiries` only. The shared BFF secret
 * and validated visitor IP are passed per call, so neither rides on public
 * content reads. This must only be constructed in the Next.js server runtime.
 */
export function createEnquiryRequest(
  options: EnquiryClientOptions,
): EnquiryRequest {
  const secret = (options.secret ?? process.env.BFF_SHARED_SECRET)?.trim();
  const visitorIp = options.visitorIp.trim();

  if (!secret) {
    throw new ApiConfigurationError(
      "BFF_SHARED_SECRET is not configured. Set it in the server environment.",
    );
  }

  if (!visitorIp || !isIP(visitorIp)) {
    throw new ApiConfigurationError(
      "A valid visitor IP is required for the enquiry request.",
    );
  }

  return {
    client: createApiClient({
      origin: options.origin,
      fetch: options.fetch ?? noStoreFetch,
    }),
    headers: {
      "X-BFF-Secret": secret,
      "X-Client-IP": visitorIp,
    },
  };
}
