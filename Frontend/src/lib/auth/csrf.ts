import "server-only";

export type CsrfCheck =
  | { ok: true }
  | { ok: false; reason: "missing" | "mismatch" };

export class CsrfError extends Error {
  readonly reason: "missing" | "mismatch";

  constructor(reason: "missing" | "mismatch") {
    super(
      reason === "missing"
        ? "The request has no Origin or Referer header."
        : "The request did not come from this site.",
    );
    this.name = "CsrfError";
    this.reason = reason;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

function originOf(value: string | null): string | null {
  if (!value || value === "null") {
    return null;
  }

  try {
    return new URL(value).origin;
  } catch {
    return null;
  }
}

/**
 * Same-origin check for BFF form posts. Both cookies are SameSite=Lax; this
 * rejects a cross-site form post that a browser still sends cookies with.
 *
 * `Origin` wins when present. `Referer` is the fallback for browsers that omit
 * `Origin` on a same-origin form POST. A request with neither fails closed.
 */
export function checkSameOrigin(input: {
  origin: string | null;
  referer: string | null;
  appOrigin: string;
}): CsrfCheck {
  const expected = originOf(input.appOrigin);

  if (!expected) {
    return { ok: false, reason: "mismatch" };
  }

  if (input.origin !== null && input.origin !== undefined) {
    return input.origin === "null" || originOf(input.origin) !== expected
      ? { ok: false, reason: "mismatch" }
      : { ok: true };
  }

  const refererOrigin = originOf(input.referer);

  if (!refererOrigin) {
    return { ok: false, reason: "missing" };
  }

  return refererOrigin === expected
    ? { ok: true }
    : { ok: false, reason: "mismatch" };
}

export function assertSameOrigin(
  input: { origin: string | null; referer: string | null },
  appOrigin: string,
): void {
  const result = checkSameOrigin({ ...input, appOrigin });

  if (!result.ok) {
    throw new CsrfError(result.reason);
  }
}
