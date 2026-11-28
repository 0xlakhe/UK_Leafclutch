import "server-only";

import type { components } from "@/lib/api/schema";

import { hashEmail } from "./email-hash";
import { firstForwardedIp, truncateUserAgent } from "./request-ip";
import type { AuthDeps } from "./types";

type AuthAuditRequest = components["schemas"]["AuthAuditRequest"];
type AuthEvent = AuthAuditRequest["event"];

export type AuditInput = {
  event: AuthEvent;
  /** Raw email is hashed here and never stored or sent. */
  email?: string | null;
  userId?: string | null;
  ip?: string | null;
  userAgent?: string | null;
};

/**
 * Record a BFF-only auth event. Failures are swallowed: an audit outage must
 * not block sign-out or a reset the user has already completed. No raw email,
 * token, password or TOTP value is ever put in the request.
 */
export async function auditAuthFailureOrEvent(
  deps: AuthDeps,
  input: AuditInput,
): Promise<void> {
  if (!input.email) {
    return;
  }

  const body: AuthAuditRequest = {
    event: input.event,
    email_hash: hashEmail(input.email),
    user_id: input.userId ?? null,
    ip: firstForwardedIp(input.ip ?? null),
    user_agent: truncateUserAgent(input.userAgent ?? null),
  };

  try {
    await deps.api.audit(body);
  } catch {
    // Audit is best effort; never surface the failure or the address.
  }
}
