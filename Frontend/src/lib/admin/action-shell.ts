import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type {
  ApiError,
  ApiFieldErrors,
  ApiResult,
} from "@/lib/api/errors";
import {
  errorState,
  successState,
  type AdminActionState,
  type AdminIssue,
} from "./action-state";
import { beginContentAction, finishAction } from "./action-guard";
import { issueFromError } from "./issue";

/**
 * One shell for every Admin form action: decode FormData, call the typed
 * FastAPI client, map errors through issueFromError, then redirect/revalidate.
 * Authorisation and business validation stay on FastAPI; routes only parse
 * values needed to construct the request.
 */
export class FormDataReader {
  constructor(private readonly data: FormData) {}

  raw(name: string): string {
    const value = this.data.get(name);
    return typeof value === "string" ? value : "";
  }

  text(name: string): string {
    return this.raw(name).trim();
  }

  optional(name: string): string | null {
    const value = this.text(name);
    return value || null;
  }

  integer(name: string): number | null {
    const value = this.raw(name).trim();
    return value ? Number.parseInt(value, 10) : null;
  }

  strings(name: string): string[] {
    return this.data
      .getAll(name)
      .filter((value): value is string => typeof value === "string");
  }
}

export type DecodeResult<T> =
  | { ok: true; value: T }
  | { ok: false; state: AdminActionState };

export function accept<T>(value: T): DecodeResult<T> {
  return { ok: true, value };
}

export function reject(
  message: string,
  fields?: ApiFieldErrors,
): DecodeResult<never> {
  return {
    ok: false,
    state: errorState({
      kind: "validation",
      code: "validation_error",
      message,
      fields,
    }),
  };
}

export function rejectState(message: string): DecodeResult<never> {
  return {
    ok: false,
    state: errorState({
      kind: "state",
      code: "invalid_state",
      message,
    }),
  };
}

export function rejectIssue(issue: AdminIssue): DecodeResult<never> {
  return { ok: false, state: errorState(issue) };
}

export type ActionSuccess = {
  message: string;
  redirectTo?: string;
  revalidate?: string[];
};

export type RunAdminActionOptions<TInput, TResult> = {
  formData: FormData;
  decode: (form: FormDataReader) => DecodeResult<TInput>;
  execute: (
    client: ApiClient,
    input: TInput,
  ) => Promise<ApiResult<TResult>>;
  success: (result: TResult, input: TInput) => ActionSuccess;
  recover?: (
    error: ApiError,
    context: { input: TInput; client: ApiClient },
  ) => Promise<AdminActionState | null>;
};

function apiFailure(error: ApiError): AdminActionState {
  return errorState(issueFromError(error));
}

export function finishApiFailure(error: ApiError): AdminActionState {
  return finishAction(apiFailure(error));
}

export async function runAdminAction<TInput, TResult>(
  options: RunAdminActionOptions<TInput, TResult>,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const decoded = options.decode(new FormDataReader(options.formData));

  if (!decoded.ok) {
    return finishAction(decoded.state);
  }

  const result = await options.execute(begin.access.client, decoded.value);

  if (result.ok) {
    const outcome = options.success(result.data, decoded.value);
    return finishAction(
      successState(outcome.message, outcome.redirectTo),
      {
        redirectTo: outcome.redirectTo,
        revalidate: outcome.revalidate,
      },
    );
  }

  if (options.recover) {
    const recovered = await options.recover(result.error, {
      input: decoded.value,
      client: begin.access.client,
    });

    if (recovered) {
      return finishAction(recovered);
    }
  }

  return finishAction(apiFailure(result.error));
}

/** Begin an Admin request whose state shape is not AdminActionState (upload preflight). */
export async function runAdminRequest<T>(
  execute: (client: ApiClient) => Promise<T>,
  onDenied: (state: AdminActionState) => T,
): Promise<T> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return onDenied(finishAction(begin.state));
  }

  return execute(begin.access.client);
}
