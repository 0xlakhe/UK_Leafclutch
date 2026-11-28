import {
  collectionMeta,
  identityLabel,
  type Collection,
  type ContentItemDetail,
} from "@/lib/admin/collections";

function PreviewValue({ value, depth = 0 }: { value: unknown; depth?: number }): React.ReactNode {
  if (value === null || value === undefined) {
    return <span className="text-muted">null</span>;
  }

  if (typeof value === "string") {
    return <span className="whitespace-pre-wrap break-words">{value}</span>;
  }

  if (typeof value === "number" || typeof value === "boolean") {
    return <span className="font-mono">{String(value)}</span>;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="text-muted">Empty list</span>;
    }

    return (
      <ol className="list-decimal space-y-2 pl-5">
        {value.map((entry, index) => (
          <li key={index}>
            <PreviewValue value={entry} depth={depth + 1} />
          </li>
        ))}
      </ol>
    );
  }

  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);

    if (entries.length === 0) {
      return <span className="text-muted">Empty object</span>;
    }

    return (
      <dl className="space-y-3">
        {entries.map(([key, entry]) => (
          <div key={key}>
            <dt className="text-xs font-medium uppercase tracking-wide text-muted">
              {key.replace(/_/g, " ")}
            </dt>
            <dd className="mt-0.5 text-sm">
              <PreviewValue value={entry} depth={depth + 1} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }

  return <span>{String(value)}</span>;
}

export function PreviewView({
  collection,
  item,
}: {
  collection: Collection;
  item: ContentItemDetail;
}) {
  const meta = collectionMeta(collection);
  const version = item.draft ?? item.published;

  return (
    <main className="space-y-8">
      <header className="space-y-3 rounded-xl border-2 border-amber-500 bg-amber-50 p-5 text-amber-950 dark:bg-amber-950 dark:text-amber-100">
        <p className="text-sm font-semibold uppercase tracking-[0.18em]">
          Staff preview · not published
        </p>
        <h1 className="break-all text-3xl font-semibold tracking-tight">
          {identityLabel(item)}
        </h1>
        <p className="text-sm">
          This authenticated preview shows the current draft exactly as stored.
          It is not the public page, carries <span className="font-mono">no-store</span>{" "}
          and <span className="font-mono">noindex</span>, and must not be shared as
          a public link.
        </p>
      </header>

      <section className="rounded-xl border border-border bg-card p-6">
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="font-medium text-muted">Collection</dt>
            <dd className="mt-1">{meta.label}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Draft state</dt>
            <dd className="mt-1">
              {item.draft_state === "in_review" ? "In review" : "Draft"}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Preview source</dt>
            <dd className="mt-1">
              {item.draft
                ? `Draft version ${item.draft.version_number}`
                : item.published
                  ? `Published version ${item.published.version_number}`
                  : "No version"}
            </dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Published pointer</dt>
            <dd className="mt-1">
              {item.published_version_id ? "Published" : "Unpublished"}
            </dd>
          </div>
        </dl>
      </section>

      <section
        aria-labelledby="preview-content-heading"
        className="rounded-xl border border-border bg-card p-6"
      >
        <h2 id="preview-content-heading" className="text-lg font-semibold">
          Preview content
        </h2>
        {version ? (
          <div className="mt-4">
            <PreviewValue value={version.data} />
          </div>
        ) : (
          <p className="mt-4 text-sm text-muted">
            There is no draft or published version to preview.
          </p>
        )}
      </section>

      {version ? (
        <details className="rounded-xl border border-border bg-card p-6">
          <summary className="cursor-pointer text-sm font-semibold">
            Raw JSON payload
          </summary>
          <pre className="mt-4 max-h-[32rem] overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-5">
            {JSON.stringify(version.data, null, 2)}
          </pre>
        </details>
      ) : null}
    </main>
  );
}
