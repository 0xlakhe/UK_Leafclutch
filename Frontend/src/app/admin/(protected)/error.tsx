"use client";

import { useEffect } from "react";

/**
 * Unexpected render failure inside the authenticated shell. The message is
 * deliberately generic: an upstream body or token must never be printed.
 */
export default function AdminError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Log the framework digest only; never the error message or payload.
    if (error.digest) {
      console.error("Admin screen failed", { digest: error.digest });
    }
  }, [error.digest]);

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">
        The admin screen could not load
      </h1>
      <p
        role="alert"
        className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
      >
        Something failed while rendering this screen. Try again; if it keeps
        happening, report it with the reference below.
      </p>
      {error.digest ? (
        <p className="text-xs text-muted">
          Reference: <span className="font-mono break-all">{error.digest}</span>
        </p>
      ) : null}
      <button
        type="button"
        onClick={reset}
        className="inline-flex min-h-11 items-center rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        Try again
      </button>
    </main>
  );
}
