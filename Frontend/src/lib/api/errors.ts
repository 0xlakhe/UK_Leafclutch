import type { components } from "./schema";

export type BackendErrorCode = components["schemas"]["Error"]["code"];
export type ApiErrorCode = BackendErrorCode | "network_error";
export type ApiFieldErrors = NonNullable<
  components["schemas"]["Error"]["fields"]
>;
export type ApiErrorDetails = NonNullable<
  components["schemas"]["Error"]["details"]
>;

export type ApiSuccess<T> = {
  ok: true;
  data: T;
  status: number;
  headers: Headers;
};

export type ApiFailure = {
  ok: false;
  error: ApiError;
  status: number | null;
};

/** Every service function resolves to this shape; it never throws for HTTP or network failures. */
export type ApiResult<T> = ApiSuccess<T> | ApiFailure;

type ApiErrorInit = {
  code: ApiErrorCode;
  message: string;
  status: number | null;
  fields?: ApiFieldErrors;
  details?: ApiErrorDetails;
  requestId?: string;
  retryAfterSeconds?: number;
  cause?: unknown;
};

const BACKEND_ERROR_CODES: readonly BackendErrorCode[] = [
  "malformed_request",
  "unauthorized",
  "invalid_token",
  "session_idle",
  "forbidden",
  "mfa_required",
  "not_found",
  "version_conflict",
  "invalid_state",
  "approval_required",
  "approval_expired",
  "privacy_unavailable",
  "privacy_notice_changed",
  "category_in_use",
  "last_admin",
  "media_in_use",
  "email_conflict",
  "validation_error",
  "rate_limited",
  "dependency_unavailable",
  "turnstile_failed",
  "internal_error",
];

const FALLBACK_CODE_BY_STATUS: Readonly<Record<number, BackendErrorCode>> = {
  400: "malformed_request",
  401: "unauthorized",
  403: "forbidden",
  404: "not_found",
  409: "invalid_state",
  422: "validation_error",
  429: "rate_limited",
  500: "internal_error",
  502: "dependency_unavailable",
  503: "dependency_unavailable",
  504: "dependency_unavailable",
};

function isBackendErrorCode(value: unknown): value is BackendErrorCode {
  return (
    typeof value === "string" &&
    (BACKEND_ERROR_CODES as readonly string[]).includes(value)
  );
}

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status: number | null;
  readonly fields?: ApiFieldErrors;
  readonly details?: ApiErrorDetails;
  readonly requestId?: string;
  readonly retryAfterSeconds?: number;
  override readonly cause?: unknown;

  constructor(init: ApiErrorInit) {
    super(
      init.message,
      init.cause === undefined ? undefined : { cause: init.cause },
    );
    this.name = "ApiError";
    this.code = init.code;
    this.status = init.status;
    this.fields = init.fields;
    this.details = init.details;
    this.requestId = init.requestId;
    this.retryAfterSeconds = init.retryAfterSeconds;
    this.cause = init.cause;
    Object.setPrototypeOf(this, new.target.prototype);
  }

  get isNetworkError(): boolean {
    return this.code === "network_error";
  }

  static network(cause: unknown): ApiError {
    if (cause instanceof ApiError) {
      return cause;
    }

    return new ApiError({
      code: "network_error",
      message:
        "Could not reach the API. Check the connection and try again.",
      status: null,
      cause,
    });
  }

  static fromResponse(response: Response, body?: unknown): ApiError {
    const envelope = readErrorEnvelope(body);
    const status = response.status;
    const fallbackCode = FALLBACK_CODE_BY_STATUS[status] ?? "internal_error";

    return new ApiError({
      code: envelope?.code ?? fallbackCode,
      message: envelope?.message ?? defaultMessage(status),
      status,
      fields: envelope?.fields,
      details: envelope?.details,
      requestId:
        envelope?.request_id ??
        response.headers.get("x-request-id") ??
        undefined,
      retryAfterSeconds: readRetryAfter(response.headers.get("retry-after")),
    });
  }
}

function defaultMessage(status: number): string {
  if (status >= 500) {
    return "The API returned a server error. Try again and quote the request id if it persists.";
  }

  return "The API rejected the request. Try again.";
}

function parseBody(body: unknown): unknown {
  if (typeof body !== "string") {
    return body;
  }

  if (!body.trim()) {
    return undefined;
  }

  try {
    return JSON.parse(body) as unknown;
  } catch {
    return undefined;
  }
}

function readErrorEnvelope(body: unknown): {
  code: BackendErrorCode;
  message: string;
  request_id?: string;
  fields?: ApiFieldErrors;
  details?: ApiErrorDetails;
} | null {
  const parsed = parseBody(body);

  if (!parsed || typeof parsed !== "object" || !("error" in parsed)) {
    return null;
  }

  const error = (parsed as { error?: unknown }).error;

  if (!error || typeof error !== "object") {
    return null;
  }

  const candidate = error as Record<string, unknown>;

  if (
    !isBackendErrorCode(candidate.code) ||
    typeof candidate.message !== "string"
  ) {
    return null;
  }

  return {
    code: candidate.code,
    message: candidate.message,
    request_id:
      typeof candidate.request_id === "string"
        ? candidate.request_id
        : undefined,
    fields: readStringRecord(candidate.fields),
    details: readObject(candidate.details),
  };
}

function readStringRecord(value: unknown): Record<string, string> | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }

  const entries = Object.entries(value).filter(
    (entry): entry is [string, string] => typeof entry[1] === "string",
  );

  return entries.length > 0 ? Object.fromEntries(entries) : undefined;
}

function readObject(value: unknown): Record<string, unknown> | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }

  return value as Record<string, unknown>;
}

function readRetryAfter(value: string | null): number | undefined {
  if (!value) {
    return undefined;
  }

  const seconds = Number(value);

  if (Number.isFinite(seconds) && seconds >= 0) {
    return Math.ceil(seconds);
  }

  const date = Date.parse(value);

  if (Number.isNaN(date)) {
    return undefined;
  }

  return Math.max(0, Math.ceil((date - Date.now()) / 1000));
}

type OpenApiResponse<T> = {
  data?: T;
  error?: unknown;
  response: Response;
};

export async function toApiResult<T>(
  operation: Promise<OpenApiResponse<T>>,
): Promise<ApiResult<T>> {
  try {
    const result = await operation;

    if (result.response.ok) {
      return {
        ok: true,
        data: (result.data ?? null) as T,
        status: result.response.status,
        headers: result.response.headers,
      };
    }

    return {
      ok: false,
      status: result.response.status,
      error: ApiError.fromResponse(result.response, result.error),
    };
  } catch (cause) {
    return {
      ok: false,
      status: null,
      error: ApiError.network(cause),
    };
  }
}
