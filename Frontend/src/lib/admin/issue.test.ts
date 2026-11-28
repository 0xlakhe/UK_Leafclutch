import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { issueFromError } from "./issue";

function error(
  code: ConstructorParameters<typeof ApiError>[0]["code"],
  status: number,
  extra: Partial<ConstructorParameters<typeof ApiError>[0]> = {},
) {
  return new ApiError({
    code,
    status,
    message: "Backend message",
    ...extra,
  });
}

describe("admin error mapping", () => {
  it("routes 401 session_idle and invalid_token to the clearing route", () => {
    expect(issueFromError(error("session_idle", 401))).toMatchObject({
      kind: "session",
      redirectTo: "/auth/session-expired?reason=idle",
    });
    expect(issueFromError(error("invalid_token", 401))).toMatchObject({
      kind: "session",
      redirectTo: "/auth/session-expired?reason=expired",
    });
  });

  it("routes mfa_required to the TOTP screen and keeps 403 recoverable", () => {
    expect(issueFromError(error("mfa_required", 403))).toMatchObject({
      kind: "mfa",
      redirectTo: "/admin/mfa",
    });

    expect(
      issueFromError(error("forbidden", 403, { requestId: "req-1" })),
    ).toMatchObject({
      kind: "forbidden",
      requestId: "req-1",
    });
  });

  it("keeps 404, 422 fields, 409 conflict details and 503 request ids", () => {
    expect(
      issueFromError(
        error("not_found", 404, { requestId: "req-404" }),
      ),
    ).toMatchObject({
      kind: "not_found",
      requestId: "req-404",
    });

    expect(
      issueFromError(
        error("validation_error", 422, {
          fields: { "data.title": "Enter a title." },
        }),
      ),
    ).toMatchObject({
      kind: "validation",
      fields: { "data.title": "Enter a title." },
    });

    expect(
      issueFromError(
        error("version_conflict", 409, {
          details: { current_version_id: "version-2" },
        }),
      ),
    ).toMatchObject({
      kind: "conflict",
      currentVersionId: "version-2",
    });

    expect(
      issueFromError(
        error("dependency_unavailable", 503, { requestId: "req-503" }),
      ),
    ).toMatchObject({
      kind: "unavailable",
      requestId: "req-503",
    });
  });
});
