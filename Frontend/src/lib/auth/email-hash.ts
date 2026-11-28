import "server-only";

import { createHash } from "node:crypto";

/**
 * SHA-256 hex of the trimmed, lowercased email. Audit records and in-memory
 * login counters never hold the raw address. Matches the backend contract.
 */
export function hashEmail(email: string): string {
  return createHash("sha256")
    .update(email.trim().toLowerCase(), "utf8")
    .digest("hex");
}
