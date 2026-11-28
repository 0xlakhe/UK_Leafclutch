import type { Metadata } from "next";
import Link from "next/link";

import {
  COLLECTION_ORDER,
  collectionMeta,
} from "@/lib/admin/collections";

export const metadata: Metadata = {
  title: "Content",
  robots: { index: false, follow: false },
};

export default function ContentIndexPage() {
  return (
    <main className="space-y-8">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Content
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">Collections</h1>
        <p className="max-w-3xl text-sm text-muted">
          Draft and publish the site&apos;s editorial records. Fixed collections
          have seeded keys and refuse create, delete and reorder; the API remains
          the authority.
        </p>
      </header>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {COLLECTION_ORDER.map((collection) => {
          const meta = collectionMeta(collection);

          return (
            <Link
              key={collection}
              href={`/admin/content/${collection}`}
              className="rounded-xl border border-border bg-card p-4 focus-visible:outline-2 focus-visible:outline-offset-2 hover:border-foreground/40"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="font-semibold">{meta.label}</h2>
                <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted">
                  {meta.fixed ? "Fixed" : meta.ordered ? "Ordered" : "Mutable"}
                </span>
              </div>
              <p className="mt-2 text-sm text-muted">{meta.description}</p>
            </Link>
          );
        })}
      </div>
    </main>
  );
}
