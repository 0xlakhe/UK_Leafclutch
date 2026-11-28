"use client";

import Link from "next/link";
import { useActionState } from "react";

import { SubmitButton } from "@/components/submit-button";
import {
  IDLE_ACTION_STATE,
  issueFieldEntries,
  type AdminActionState,
  type AdminFormAction,
} from "@/lib/admin/action-state";

export function AdminActionFeedback({
  state,
  reloadHref,
}: {
  state: AdminActionState;
  reloadHref?: string;
}) {
  if (state.status === "idle") {
    return null;
  }

  if (state.status === "success") {
    return (
      <p
        role="status"
        className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
      >
        {state.message}
      </p>
    );
  }

  const issue = state.issue;
  const fields = issueFieldEntries(issue);

  return (
    <div
      role="alert"
      className="space-y-2 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
    >
      <p className="font-medium">{issue.message}</p>
      {fields.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5">
          {fields.map(([field, message]) => (
            <li key={field}>
              <span className="font-mono text-xs">{field}</span>: {message}
            </li>
          ))}
        </ul>
      ) : null}
      {issue.kind === "conflict" && reloadHref ? (
        <p>
          <Link href={reloadHref} className="font-medium underline underline-offset-4">
            Reload the current item
          </Link>
          {issue.currentVersionId ? (
            <span className="ml-2 text-xs">
              (current draft {issue.currentVersionId})
            </span>
          ) : null}
        </p>
      ) : null}
      {issue.retryAfterSeconds ? (
        <p className="text-xs">Try again in {issue.retryAfterSeconds} seconds.</p>
      ) : null}
      <p className="text-xs">
        Code: <span className="font-mono">{issue.code}</span>
        {issue.requestId ? (
          <>
            {" "}
            · Request id:{" "}
            <span className="font-mono break-all">{issue.requestId}</span>
          </>
        ) : null}
      </p>
    </div>
  );
}

export function AdminActionForm({
  action,
  children,
  submitLabel,
  pendingLabel,
  reloadHref,
  className = "",
  buttonClassName = "",
}: {
  action: AdminFormAction;
  children?: React.ReactNode;
  submitLabel: string;
  pendingLabel: string;
  reloadHref?: string;
  className?: string;
  buttonClassName?: string;
}) {
  const [state, formAction] = useActionState(action, IDLE_ACTION_STATE);

  return (
    <form action={formAction} className={`space-y-3 ${className}`}>
      {children}
      <SubmitButton pendingLabel={pendingLabel} className={buttonClassName}>
        {submitLabel}
      </SubmitButton>
      <AdminActionFeedback state={state} reloadHref={reloadHref} />
    </form>
  );
}
