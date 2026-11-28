export default function AdminLoading() {
  return (
    <main className="space-y-4" aria-busy="true">
      <p role="status" className="text-sm text-muted">
        Loading the admin screen…
      </p>
      <div className="h-8 w-56 animate-pulse rounded-md bg-card motion-reduce:animate-none" />
      <div className="h-40 w-full animate-pulse rounded-xl bg-card motion-reduce:animate-none" />
    </main>
  );
}
