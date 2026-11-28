import Link from "next/link";

import { LINK_CLASS } from "@/components/admin/admin-ui";
import { ADMIN_SECTIONS, type AdminSection } from "@/lib/admin/sections";

/**
 * A direct visit by an Editor. Hiding navigation is convenience only; FastAPI
 * re-checks the role and aal2 on every request, so this screen is honest about
 * the refusal instead of pretending the route does not exist.
 */
export function AdminForbidden({ section }: { section: AdminSection }) {
  const meta = ADMIN_SECTIONS[section];

  return (
    <main className="space-y-6">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Leafclutch UK admin
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">
          You do not have access
        </h1>
        <p className="max-w-2xl text-muted">{meta.forbidden}</p>
      </header>

      <section
        role="alert"
        className="space-y-3 rounded-xl border border-red-300 bg-red-50 p-5 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
      >
        <p>
          The {meta.label} screen is restricted to the Admin role. Every request
          is checked again by the API, so this is not just a hidden link.
        </p>
      </section>

      <div className="flex flex-wrap gap-4">
        <Link href="/admin" className={LINK_CLASS}>
          Back to dashboard
        </Link>
        <Link href="/admin/content" className={LINK_CLASS}>
          Go to content
        </Link>
      </div>
    </main>
  );
}
