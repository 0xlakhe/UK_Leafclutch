import Link from "next/link";

import {
  issueFieldEntries,
  type AdminIssue,
} from "@/lib/admin/action-state";

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4";

export function AdminIssuePanel({
  issue,
  title,
  backHref = "/admin/content",
  backLabel = "Back to content",
  retryHref,
}: {
  issue: AdminIssue;
  title?: string;
  backHref?: string;
  backLabel?: string;
  retryHref?: string;
}) {
  const fields = issueFieldEntries(issue);
  const heading =
    title ??
    (issue.kind === "forbidden"
      ? "You do not have access"
      : issue.kind === "not_found"
        ? "Not found"
        : issue.kind === "unavailable"
          ? "Temporarily unavailable"
          : issue.kind === "conflict"
            ? "The item changed"
            : "The content screen could not load");

  return (
    <main className="space-y-6">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Leafclutch UK admin
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">{heading}</h1>
      </header>

      <section
        role="alert"
        className="space-y-3 rounded-xl border border-red-300 bg-red-50 p-5 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
      >
        <p>{issue.message}</p>
        {fields.length > 0 ? (
          <ul className="list-disc space-y-1 pl-5">
            {fields.map(([field, message]) => (
              <li key={field}>
                <span className="font-mono text-xs">{field}</span>: {message}
              </li>
            ))}
          </ul>
        ) : null}
        <dl className="grid gap-2 text-xs sm:grid-cols-2">
          <div>
            <dt className="font-medium">Code</dt>
            <dd className="font-mono">{issue.code}</dd>
          </div>
          {issue.requestId ? (
            <div>
              <dt className="font-medium">Request id</dt>
              <dd className="font-mono break-all">{issue.requestId}</dd>
            </div>
          ) : null}
        </dl>
      </section>

      <div className="flex flex-wrap gap-4">
        {retryHref ? (
          <Link href={retryHref} className={LINK_CLASS}>
            Try again
          </Link>
        ) : null}
        <Link href={backHref} className={LINK_CLASS}>
          {backLabel}
        </Link>
      </div>
    </main>
  );
}
