import type { components } from "@/lib/api/schema";

export type AuditEntry = components["schemas"]["AuditEntry"];

export const FILTERED = "[Filtered]";

/**
 * Defence in depth. FastAPI already replaces hash-, token-, secret-, email- and
 * note-shaped keys in `changes` and masks `summary`. The UI repeats the rule so
 * an unexpected payload still cannot print personal data, credentials or note
 * bodies.
 */
const SENSITIVE_KEY =
  /(hash|token|secret|password|passcode|recovery|authorization|bearer|session|cookie|email|note|body|message|content|ip|user.?agent|phone|address)/i;

const EMAIL_PATTERN = /[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']+/g;
const BEARER_PATTERN = /\bBearer\s+[A-Za-z0-9._~+/=-]+/gi;
const MAX_LENGTH = 300;

export type AuditChange = { key: string; value: string };

function maskText(value: string): string {
  const collapsed = value.replace(/\s+/g, " ").trim();
  const masked = collapsed
    .replace(BEARER_PATTERN, FILTERED)
    .replace(EMAIL_PATTERN, FILTERED);

  return masked.length > MAX_LENGTH
    ? `${masked.slice(0, MAX_LENGTH)}…`
    : masked;
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }

  if (typeof value === "string") {
    return maskText(value) || "—";
  }

  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }

  return FILTERED;
}

export function safeAuditChanges(
  changes: Record<string, unknown> | null | undefined,
): AuditChange[] {
  if (!changes) {
    return [];
  }

  return Object.entries(changes).map(([key, value]) => ({
    key,
    value: SENSITIVE_KEY.test(key) ? FILTERED : displayValue(value),
  }));
}

export function safeAuditSummary(summary: string): string {
  return maskText(summary);
}
