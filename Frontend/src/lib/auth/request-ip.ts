import "server-only";

import { isIP } from "node:net";

/** First valid address from X-Forwarded-For/X-Real-IP, otherwise null. */
export function firstForwardedIp(header: string | null): string | null {
  if (!header) {
    return null;
  }

  const candidate = header.split(",")[0]?.trim();

  if (!candidate) {
    return null;
  }

  return isIP(candidate) ? candidate : null;
}

export function truncateUserAgent(value: string | null): string | null {
  if (!value) {
    return null;
  }

  return value.slice(0, 512);
}
