import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col justify-center gap-6 px-6 py-16">
      <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
        Leafclutch UK
      </p>
      <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
        Frontend foundation
      </h1>
      <p className="max-w-2xl text-lg leading-8 text-muted">
        The public site and admin panel are not implemented yet. The typed API
        service layer is ready for the next slice.
      </p>
      <div>
        <Link
          href="/status"
          className="inline-flex rounded-md border border-border bg-card px-4 py-2 text-sm font-medium hover:bg-border/30 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          View API status
        </Link>
      </div>
    </main>
  );
}
