import type { ApiError } from "@/lib/api/errors";
import type { AdminIssue } from "./action-state";

function currentVersionId(error: ApiError): string | undefined {
  const value = error.details?.current_version_id;
  return typeof value === "string" ? value : undefined;
}

/**
 * One mapping from the backend error envelope to an admin screen state.
 * Authorisation failures redirect to the existing BFF routes; everything else
 * is recoverable in place and carries the request id for support.
 */
export function issueFromError(error: ApiError): AdminIssue {
  const requestId = error.requestId;

  if (error.status === 401) {
    return {
      kind: "session",
      code: error.code,
      message:
        error.code === "session_idle"
          ? "Your session expired after 12 hours of inactivity. Sign in again."
          : "Your session expired. Sign in again.",
      requestId,
      redirectTo:
        error.code === "session_idle"
          ? "/auth/session-expired?reason=idle"
          : "/auth/session-expired?reason=expired",
    };
  }

  if (error.code === "mfa_required") {
    return {
      kind: "mfa",
      code: error.code,
      message: "This operation needs a two-factor sign-in. Complete TOTP to continue.",
      requestId,
      redirectTo: "/admin/mfa",
    };
  }

  if (error.status === 403 || error.code === "forbidden") {
    return {
      kind: "forbidden",
      code: error.code,
      message:
        error.message || "Your role does not allow this operation.",
      requestId,
    };
  }

  if (error.status === 404 || error.code === "not_found") {
    return {
      kind: "not_found",
      code: error.code,
      message: "The item was not found, or it is no longer available.",
      requestId,
    };
  }

  if (error.code === "version_conflict") {
    return {
      kind: "conflict",
      code: error.code,
      message: "This item changed since you loaded it. Reload before saving again.",
      requestId,
      currentVersionId: currentVersionId(error),
    };
  }

  if (error.status === 422 || error.code === "validation_error") {
    return {
      kind: "validation",
      code: error.code,
      message: error.message || "Check the highlighted fields.",
      requestId,
      fields: error.fields,
    };
  }

  if (
    error.code === "approval_required" ||
    error.code === "approval_expired"
  ) {
    return {
      kind: "approval",
      code: error.code,
      message:
        error.code === "approval_expired"
          ? "The approval for this version has expired. Record a new approval before publishing or rolling back."
          : "This version needs an active approval before it can be published or rolled back.",
      requestId,
    };
  }

  if (
    error.code === "invalid_state" ||
    error.code === "category_in_use" ||
    error.code === "media_in_use"
  ) {
    return {
      kind: "state",
      code: error.code,
      message: error.message || "This action is not allowed from the current state.",
      requestId,
    };
  }

  if (error.code === "last_admin") {
    return {
      kind: "state",
      code: error.code,
      message:
        "The last active Admin cannot be demoted or disabled. Promote another Admin first.",
      requestId,
    };
  }

  if (error.code === "email_conflict") {
    return {
      kind: "state",
      code: error.code,
      message:
        "That email already belongs to a staff account or a pending invite.",
      requestId,
    };
  }

  if (
    error.code === "dependency_unavailable" ||
    error.isNetworkError ||
    (error.status !== null && error.status >= 500)
  ) {
    return {
      kind: "unavailable",
      code: error.code,
      message:
        "The API is temporarily unavailable. Try again, and quote the request id if it persists.",
      requestId,
      retryAfterSeconds: error.retryAfterSeconds,
    };
  }

  return {
    kind: "error",
    code: error.code,
    message: error.message || "The request failed.",
    requestId,
  };
}

export function isRedirectIssue(issue: AdminIssue): issue is AdminIssue & {
  redirectTo: string;
} {
  return Boolean(issue.redirectTo);
}
