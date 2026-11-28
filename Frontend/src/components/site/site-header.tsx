import Link from "next/link";

import type { SiteSettings } from "@/lib/site/content";

export function SiteHeader({ site }: { site: SiteSettings }) {
  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:inline-flex focus:min-h-11 focus:items-center focus:rounded-md focus:bg-background focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:outline-2"
      >
        Skip to main content
      </a>
      <header className="border-b border-border bg-background">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-2 sm:px-6 lg:px-8">
          <Link
            href="/"
            className="inline-flex min-h-11 max-w-full items-center break-words text-base font-semibold tracking-tight focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            {site.legal_name}
          </Link>
          <nav aria-label="Primary">
            <ul className="flex flex-wrap items-center gap-1">
              <li>
                <Link
                  href="/"
                  className="inline-flex min-h-11 items-center rounded-md px-3 text-sm font-medium hover:bg-border/30 focus-visible:outline-2 focus-visible:outline-offset-2"
                >
                  Home
                </Link>
              </li>
              <li>
                <Link
                  href="/#contact"
                  className="inline-flex min-h-11 items-center rounded-md px-3 text-sm font-medium hover:bg-border/30 focus-visible:outline-2 focus-visible:outline-offset-2"
                >
                  Contact
                </Link>
              </li>
            </ul>
          </nav>
        </div>
      </header>
    </>
  );
}
