import Link from "next/link";

import type { LegalPage } from "@/lib/site/content";
import { formatEffectiveDate } from "@/lib/site/format";
import { LEGAL_PAGE_LABELS } from "@/lib/site/legal";

import { Markdown } from "./markdown";

export function LegalPageView({ page }: { page: LegalPage }) {
  const title = page.title.trim() || LEGAL_PAGE_LABELS[page.key];

  return (
    <main
      id="main-content"
      className="mx-auto w-full max-w-3xl px-4 py-12 sm:px-6 lg:px-8"
    >
      <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
        {LEGAL_PAGE_LABELS[page.key]}
      </p>
      <h1 className="mt-2 break-words text-3xl font-semibold tracking-tight sm:text-4xl">
        {title}
      </h1>
      <p className="mt-3 text-sm text-muted">
        Version {page.version_number} · Effective{" "}
        <time dateTime={page.effective_on}>
          {formatEffectiveDate(page.effective_on)}
        </time>
      </p>

      <div className="mt-8">
        <Markdown>{page.body}</Markdown>
      </div>

      <div className="mt-12 border-t border-border pt-6">
        <Link
          href="/"
          className="inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          Back to home
        </Link>
      </div>
    </main>
  );
}
