import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { AdminIssuePanel } from "@/components/admin/admin-issue-panel";
import { getAdminAccess } from "@/lib/admin/access";
import { collectionMeta } from "@/lib/admin/collections";
import { issueFromError } from "@/lib/admin/issue";
import { loadDashboard, type Dashboard } from "@/lib/admin/service-data";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Admin",
  robots: { index: false, follow: false },
};

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

function format(value: string | null): string {
  if (!value) {
    return "Not recorded";
  }

  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? "Not recorded" : dateFormatter.format(date);
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
  );
}

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4";

export default async function AdminHomePage() {
  const access = await getAdminAccess();

  if (!access.ok) {
    if (access.kind === "redirect") {
      redirect(access.to);
    }

    return (
      <AdminIssuePanel
        issue={{
          kind: "unavailable",
          code: "unavailable",
          message: access.message,
          requestId: access.requestId,
        }}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin"
      />
    );
  }

  const { profile, session } = access;
  const result = await loadDashboard(access.client);

  if (!result.ok) {
    const issue = issueFromError(result.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return (
      <AdminIssuePanel
        issue={issue}
        backHref="/admin"
        backLabel="Back to dashboard"
        retryHref="/admin"
      />
    );
  }

  const data: Dashboard = result.data;

  return (
    <main className="space-y-8">
      <header className="space-y-2">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
          Dashboard
        </p>
        <h1 className="text-3xl font-semibold tracking-tight">
          Signed in as {profile.name}
        </h1>
        <p className="max-w-3xl text-sm text-muted">
          Review drafts, run the content lifecycle and open an authenticated staff
          preview. Publishing, rollback, delete, ordering and approvals stay
          Admin-only and are checked again by FastAPI. Overview generated{" "}
          {format(data.generated_at)}.
        </p>
      </header>

      <section aria-labelledby="dashboard-content-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="dashboard-content-heading" className="text-xl font-semibold">
            Content
          </h2>
          <Link href="/admin/content" className={LINK_CLASS}>
            Browse content
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <Stat label="Items" value={data.content.totals.items} />
          <Stat label="Draft" value={data.content.totals.draft} />
          <Stat label="In review" value={data.content.totals.in_review} />
          <Stat label="Published" value={data.content.totals.published} />
          <Stat label="Unpublished" value={data.content.totals.unpublished} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data.content.collections.map((counts) => {
            const meta = collectionMeta(counts.collection);

            return (
              <Link
                key={counts.collection}
                href={`/admin/content/${counts.collection}`}
                className="rounded-xl border border-border bg-card p-4 focus-visible:outline-2 focus-visible:outline-offset-2 hover:border-foreground/40"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold">{meta.label}</h3>
                  {meta.fixed ? (
                    <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted">
                      Fixed
                    </span>
                  ) : null}
                </div>
                <p className="mt-2 text-sm text-muted">
                  {counts.items} items · {counts.draft} draft ·{" "}
                  {counts.in_review} in review · {counts.published} published ·{" "}
                  {counts.unpublished} unpublished
                </p>
              </Link>
            );
          })}
        </div>
      </section>

      <section aria-labelledby="dashboard-approvals-heading" className="space-y-4">
        <h2 id="dashboard-approvals-heading" className="text-xl font-semibold">
          Approvals
        </h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Active" value={data.approvals.active} />
          <Stat label="Expiring soon" value={data.approvals.expiring_soon} />
          <Stat label="Expired" value={data.approvals.expired} />
        </div>
        {data.approvals.expiring.length > 0 ? (
          <ul className="space-y-2 rounded-xl border border-border bg-card p-4 text-sm">
            {data.approvals.expiring.map((approval) => (
              <li key={approval.id} className="flex flex-wrap justify-between gap-2">
                <span>
                  {approval.title}{" "}
                  <span className="text-muted">
                    ({approval.kind === "project" ? "Project" : "Proof item"})
                  </span>
                </span>
                <span className="text-muted">Expires {approval.expires_on}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">
            No approvals expire within {data.expiry_window_days} days.
          </p>
        )}
      </section>

      <section aria-labelledby="dashboard-media-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="dashboard-media-heading" className="text-xl font-semibold">
            Media
          </h2>
          <Link href="/admin/media" className={LINK_CLASS}>
            Open media library
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Total" value={data.media.total} />
          <Stat label="Public" value={data.media.public} />
          <Stat label="Private" value={data.media.private} />
        </div>
      </section>

      {data.enquiries ? (
        <section aria-labelledby="dashboard-enquiries-heading" className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2 id="dashboard-enquiries-heading" className="text-xl font-semibold">
              Enquiries
            </h2>
            <Link href="/admin/enquiries" className={LINK_CLASS}>
              View enquiries
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="New" value={data.enquiries.new} />
            <Stat label="In progress" value={data.enquiries.in_progress} />
            <Stat label="Closed" value={data.enquiries.closed} />
            <Stat label="Awaiting reply" value={data.enquiries.awaiting_reply} />
          </div>
          {data.enquiries.latest.length > 0 ? (
            <ul className="space-y-2 rounded-xl border border-border bg-card p-4 text-sm">
              {data.enquiries.latest.map((enquiry) => (
                <li key={enquiry.id} className="flex flex-wrap justify-between gap-2">
                  <span>
                    {enquiry.status}{" "}
                    <span className="text-muted">· {format(enquiry.created_at)}</span>
                  </span>
                  <span className="text-muted">
                    {enquiry.first_replied_at
                      ? `First replied ${format(enquiry.first_replied_at)}`
                      : "No reply yet"}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">No enquiries yet.</p>
          )}
        </section>
      ) : null}

      {data.staff ? (
        <section aria-labelledby="dashboard-staff-heading" className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2 id="dashboard-staff-heading" className="text-xl font-semibold">
              Staff
            </h2>
            <Link href="/admin/users" className={LINK_CLASS}>
              Manage staff
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            <Stat label="Active staff" value={data.staff.active} />
            <Stat label="Admins" value={data.staff.admins} />
            <Stat label="Editors" value={data.staff.editors} />
            <Stat label="Pending invites" value={data.staff.pending_invites} />
            <Stat label="Expiring invites" value={data.staff.expiring_invites} />
          </div>
        </section>
      ) : null}

      {data.audit ? (
        <section aria-labelledby="dashboard-audit-heading" className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2 id="dashboard-audit-heading" className="text-xl font-semibold">
              Recent audit activity
            </h2>
            <Link href="/admin/audit" className={LINK_CLASS}>
              Open audit log
            </Link>
          </div>
          <p className="text-sm text-muted">
            Last entry {format(data.audit.last_entry_at)}
          </p>
          {data.audit.latest.length > 0 ? (
            <ul className="space-y-2 rounded-xl border border-border bg-card p-4 text-sm">
              {data.audit.latest.map((entry) => (
                <li key={entry.id} className="flex flex-wrap justify-between gap-2">
                  <span>
                    <span className="font-mono">{entry.action}</span>{" "}
                    <span className="text-muted">· {entry.entity_type}</span>
                  </span>
                  <span className="text-muted">{format(entry.created_at)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">No audit entries recorded.</p>
          )}
        </section>
      ) : null}

      <section
        aria-labelledby="profile-heading"
        className="rounded-xl border border-border bg-card p-6"
      >
        <h2 id="profile-heading" className="text-lg font-semibold">
          Your profile and session
        </h2>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="font-medium text-muted">Email</dt>
            <dd className="mt-1 break-all">{profile.email}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Role</dt>
            <dd className="mt-1">{profile.role}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Authenticator enrolled</dt>
            <dd className="mt-1">{format(profile.mfa_enrolled_at)}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Last sign-in</dt>
            <dd className="mt-1">{format(profile.last_sign_in_at)}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Session assurance</dt>
            <dd className="mt-1 font-mono">{session.aal}</dd>
          </div>
          <div>
            <dt className="font-medium text-muted">Idle session expires</dt>
            <dd className="mt-1">{format(session.idle_expires_at)}</dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
