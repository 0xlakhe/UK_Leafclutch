import Link from "next/link";

export function AdminPlaceholder({
  title,
  description,
  roleNote,
}: {
  title: string;
  description: string;
  roleNote?: string;
}) {
  return (
    <main className="space-y-6">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Leafclutch UK admin
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        <p className="max-w-2xl text-muted">{description}</p>
      </header>

      <section className="space-y-3 rounded-xl border border-border bg-card p-6">
        <h2 className="text-lg font-semibold">Arrives in F5</h2>
        <p className="text-sm text-muted">
          This is a functional placeholder. The route is behind the existing
          admin session and aal2 guard, but the working screen is deliberately
          not built in F4.
        </p>
        {roleNote ? <p className="text-sm">{roleNote}</p> : null}
        <Link
          href="/admin/content"
          className="inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4"
        >
          Go to content
        </Link>
      </section>
    </main>
  );
}
