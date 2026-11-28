import "server-only";

import { headers } from "next/headers";

import { firstForwardedIp, truncateUserAgent } from "./request-ip";

export type BffRequestMeta = {
  origin: string | null;
  referer: string | null;
  ip: string | null;
  userAgent: string | null;
};

export async function readBffRequestMeta(): Promise<BffRequestMeta> {
  const requestHeaders = await headers();

  return {
    origin: requestHeaders.get("origin"),
    referer: requestHeaders.get("referer"),
    ip: firstForwardedIp(
      requestHeaders.get("x-forwarded-for") ??
        requestHeaders.get("x-real-ip"),
    ),
    userAgent: truncateUserAgent(requestHeaders.get("user-agent")),
  };
}
