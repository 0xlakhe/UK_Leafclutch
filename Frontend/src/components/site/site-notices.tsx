import Link from "next/link";

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2";

export function PublicUnavailable({
  state,
}: {
  state: "unpublished" | "unavailable";
}) {
  const unpublished = state === "unpublished";

  return (
    <main
      id="main-content"
      className="mx-auto flex min-h-screen w-full max-w-2xl flex-col justify-center gap-4 px-4 py-16 sm:px-6"
    >
      <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
        Leafclutch UK
      </p>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
        {unpublished
          ? "This site is not published yet"
          : "This site is temporarily unavailable"}
      </h1>
      <p className="text-muted">
        {unpublished
          ? "The site content has not been published. Please check back later."
          : "The site content could not be loaded. Please try again shortly."}
      </p>
      {unpublished ? null : (
        <div>
          <Link href="/" prefetch={false} className={LINK_CLASS}>
            Try again
          </Link>
        </div>
      )}
    </main>
  );
}

export function ContentUnavailable({
  title,
  message,
  contactEmail,
}: {
  title: string;
  message: string;
  contactEmail?: string;
}) {
  return (
    <main
      id="main-content"
      className="mx-auto flex w-full max-w-2xl flex-col gap-4 px-4 py-16 sm:px-6"
    >
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
        {title}
      </h1>
      <p className="text-muted">{message}</p>
      {contactEmail ? (
        <p className="text-sm">
          You can email{" "}
          <a
            href={`mailto:${contactEmail}`}
            className="break-all font-medium underline underline-offset-4"
          >
            {contactEmail}
          </a>{" "}
          instead.
        </p>
      ) : null}
      <div>
        <Link href="/" className={LINK_CLASS}>
          Go to the home page
        </Link>
      </div>
    </main>
  );
}

export function NotFoundContent() {
  return (
    <main
      id="main-content"
      className="mx-auto flex w-full max-w-2xl flex-col gap-4 px-4 py-16 sm:px-6"
    >
      <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
        Leafclutch UK
      </p>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
        Page not found
      </h1>
      <p className="text-muted">
        The page you asked for does not exist or is not published.
      </p>
      <div>
        <Link href="/" className={LINK_CLASS}>
          Go to the home page
        </Link>
      </div>
    </main>
  );
}
