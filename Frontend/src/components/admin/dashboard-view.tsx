import Link from "next/link";
import type { ReactNode } from "react";

import {
  Badge,
  EmptyState,
  LINK_CLASS,
} from "@/components/admin/admin-ui";
import { statusLabel } from "@/lib/admin/collections";
import {
  dashboardApprovalHref,
  dashboardApprovalTitle,
  dashboardReviewItemHref,
  dashboardReviewSection,
  dashboardReviewTitle,
  dashboardSections,
  type DashboardReviewQueueItem,
  type DashboardSectionRow,
  type DashboardSummary,
} from "@/lib/admin/dashboard";
import {
  formatDate,
  formatDateTime,
  NOT_RECORDED,
} from "@/lib/admin/format";
import type { components } from "@/lib/api/schema";

type AdminProfile = components["schemas"]["User"];
type AdminSession = components["schemas"]["SessionInfo"];

const RAIL_LINK_CLASS =
  "inline-flex min-h-11 items-center text-xs font-medium text-muted underline underline-offset-4 decoration-border hover:text-foreground hover:decoration-foreground focus-visible:outline-2 focus-visible:outline-offset-2";

const ITEM_LINK_CLASS =
  "inline-flex min-h-11 max-w-full items-center break-words text-left font-medium underline underline-offset-4 decoration-border hover:decoration-foreground focus-visible:outline-2 focus-visible:outline-offset-2";

function plural(count: number, singular: string, pluralForm?: string): string {
  const word = count === 1 ? singular : (pluralForm ?? `${singular}s`);
  return `${count} ${word}`;
}

function CountCell({
  label,
  value,
  emphasis = false,
}: {
  label: string;
  value: number;
  emphasis?: boolean;
}) {
  return (
    <td
      className={`px-2 py-3 text-right tabular-nums max-md:flex max-md:items-baseline max-md:justify-between max-md:px-0 max-md:py-0.5 ${
        emphasis ? "font-medium" : ""
      }`}
    >
      <span className="text-xs text-muted md:hidden">{label}</span>
      <span>{value}</span>
    </td>
  );
}

function ContentPipeline({
  pipeline,
}: {
  pipeline: DashboardSummary["content"]["pipeline"];
}) {
  const cells = [
    { label: "Draft", value: pipeline.draft },
    { label: "In review", value: pipeline.in_review },
    { label: "Unpublished changes", value: pipeline.unpublished_changes },
    { label: "Published", value: pipeline.published },
    { label: "Total", value: pipeline.total },
  ];

  return (
    <section
      aria-labelledby="dashboard-pipeline-heading"
      className="bg-foreground text-background dark:bg-border dark:text-foreground"
    >
      <div className="px-5 pt-5 sm:px-6">
        <h2
          id="dashboard-pipeline-heading"
          className="text-sm font-medium text-background/70 dark:text-foreground/70"
        >
          Content pipeline
        </h2>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-px bg-background/15 sm:grid-cols-3 xl:grid-cols-5 dark:bg-foreground/10">
        {cells.map((cell) => (
          <div
            key={cell.label}
            className="flex flex-col gap-3 bg-foreground p-5 sm:p-6 dark:bg-border"
          >
            <dt className="text-sm text-background/75 dark:text-foreground/75">
              {cell.label}
            </dt>
            <dd className="text-4xl font-semibold leading-none tracking-tight tabular-nums sm:text-5xl">
              {cell.value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function SectionTable({ rows }: { rows: DashboardSectionRow[] }) {
  return (
    <table className="w-full border-collapse text-sm max-md:block">
      <caption className="sr-only">Content by section</caption>
      <thead className="border-b border-border text-left text-xs text-muted max-md:hidden">
        <tr>
          <th scope="col" className="py-2 pr-4 font-medium">
            Section
          </th>
          <th scope="col" className="px-2 py-2 text-right font-medium">
            Total
          </th>
          <th scope="col" className="py-2 pl-2 text-right font-medium">
            To review
          </th>
        </tr>
      </thead>
      <tbody className="max-md:block">
        {rows.map((row) => (
          <tr
            key={row.id}
            className="border-b border-border/70 max-md:block max-md:py-3"
          >
            <th
              scope="row"
              className="pr-4 text-left font-normal max-md:block max-md:py-0"
            >
              <Link
                href={row.href}
                className="inline-flex min-h-11 items-center font-medium underline-offset-4 hover:underline focus-visible:underline"
              >
                {row.label}
              </Link>
            </th>
            <CountCell label="Total" value={row.total} />
            <CountCell
              label="To review"
              value={row.to_review}
              emphasis={row.to_review > 0}
            />
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ReviewQueueItemRow({ item }: { item: DashboardReviewQueueItem }) {
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 p-4">
      <div className="min-w-0 space-y-1">
        <Link href={dashboardReviewItemHref(item)} className={ITEM_LINK_CLASS}>
          {dashboardReviewTitle(item) || "Untitled"}
        </Link>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
          <span>{dashboardReviewSection(item)}</span>
          <span aria-hidden="true">·</span>
          <Badge tone={item.status === "in_review" ? "info" : "neutral"}>
            {statusLabel(item.status)}
          </Badge>
          <span aria-hidden="true">·</span>
          <span>{item.owner ?? NOT_RECORDED}</span>
        </div>
      </div>
      <time
        dateTime={item.updated_at}
        className="shrink-0 text-xs text-muted tabular-nums"
      >
        {formatDateTime(item.updated_at)}
      </time>
    </li>
  );
}

function ReviewQueue({
  queue,
}: {
  queue: DashboardSummary["content"]["review_queue"];
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h3
          id="dashboard-review-heading"
          className="text-base font-semibold tracking-tight"
        >
          Review queue
        </h3>
        <p className="text-sm text-muted tabular-nums">
          Total {queue.total}
          {queue.items.length > 0
            ? ` · showing the newest ${queue.items.length}`
            : ""}
        </p>
      </div>
      {queue.items.length === 0 ? (
        <EmptyState>No items are in the review queue.</EmptyState>
      ) : (
        <ul
          aria-label="Review queue"
          className="divide-y divide-border/70 rounded-xl border border-border bg-card"
        >
          {queue.items.map((item) => (
            <ReviewQueueItemRow key={item.id} item={item} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ContentSection({
  content,
}: {
  content: DashboardSummary["content"];
}) {
  return (
    <section
      aria-labelledby="dashboard-content-heading"
      className="space-y-8"
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2
            id="dashboard-content-heading"
            className="text-lg font-semibold tracking-tight"
          >
            Content
          </h2>
          <Link href="/admin/content" className={LINK_CLASS}>
            All content
          </Link>
        </div>
        <SectionTable rows={dashboardSections(content)} />
      </div>
      <ReviewQueue queue={content.review_queue} />
    </section>
  );
}

function ApprovalsSection({
  approvals,
  canManage,
}: {
  approvals: DashboardSummary["approvals"];
  canManage: boolean;
}) {
  return (
    <section
      aria-labelledby="dashboard-approvals-heading"
      className="space-y-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2
          id="dashboard-approvals-heading"
          className="text-lg font-semibold tracking-tight"
        >
          Approvals
        </h2>
        {canManage ? (
          <Link href="/admin/approvals" className={LINK_CLASS}>
            All approvals
          </Link>
        ) : (
          <span className="text-xs text-muted">Admin-managed</span>
        )}
      </div>

      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted tabular-nums">
        <span>{approvals.active} active</span>
        <span aria-hidden="true">·</span>
        <span>
          Next expiry:{" "}
          {approvals.next_expiry ? formatDate(approvals.next_expiry) : "None"}
        </span>
      </p>

      {approvals.expiring.length === 0 ? (
        <EmptyState>
          No approvals expire within {approvals.expiring_window_days} days.
        </EmptyState>
      ) : (
        <ul
          aria-label="Expiring approvals"
          className="divide-y divide-border/70 border-y border-border"
        >
          {approvals.expiring.map((approval) => (
            <li
              key={approval.id}
              className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-3 text-sm"
            >
              <div className="min-w-0 space-y-1">
                <Link
                  href={dashboardApprovalHref(approval)}
                  className={ITEM_LINK_CLASS}
                >
                  {dashboardApprovalTitle(approval)}
                </Link>
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                  <span>{approval.record_kind}</span>
                  <span aria-hidden="true">·</span>
                  <span>{plural(approval.days_left, "day")} left</span>
                </p>
              </div>
              <p className="shrink-0 text-xs text-muted">
                Expires{" "}
                <time dateTime={approval.expires_on} className="tabular-nums">
                  {formatDate(approval.expires_on)}
                </time>
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function RailSection({
  id,
  title,
  href,
  action,
  children,
}: {
  id: string;
  title: string;
  href?: string;
  action?: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id={id} className="text-sm font-semibold tracking-tight">
          {title}
        </h2>
        {href && action ? (
          <Link href={href} className={RAIL_LINK_CLASS}>
            {action}
          </Link>
        ) : null}
      </div>
      {children}
    </section>
  );
}

function CountLedger({
  rows,
}: {
  rows: { label: string; value: string | number }[];
}) {
  return (
    <dl className="text-sm">
      {rows.map((row) => (
        <div
          key={row.label}
          className="flex items-baseline justify-between gap-4 border-b border-border/60 py-1.5 last:border-b-0"
        >
          <dt className="text-muted">{row.label}</dt>
          <dd className="text-right font-medium tabular-nums">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function MediaRail({ media }: { media: DashboardSummary["media"] }) {
  return (
    <RailSection
      id="dashboard-media-heading"
      title="Media"
      href="/admin/media"
      action="Open media library"
    >
      <CountLedger
        rows={[
          { label: "Total", value: media.total },
          { label: "Private", value: media.private },
        ]}
      />
    </RailSection>
  );
}

function EnquiriesRail({
  enquiries,
}: {
  enquiries: NonNullable<DashboardSummary["enquiries"]>;
}) {
  return (
    <RailSection
      id="dashboard-enquiries-heading"
      title="Enquiries"
      href="/admin/enquiries"
      action="All enquiries"
    >
      <CountLedger
        rows={[
          { label: "Total", value: enquiries.total },
          { label: "New", value: enquiries.new },
          { label: "In progress", value: enquiries.in_progress },
          { label: "Closed", value: enquiries.closed },
          {
            label: "Oldest unanswered",
            value:
              enquiries.oldest_unanswered_days === null
                ? "None"
                : plural(enquiries.oldest_unanswered_days, "day"),
          },
        ]}
      />
    </RailSection>
  );
}

function StaffRail({
  staff,
}: {
  staff: NonNullable<DashboardSummary["staff"]>;
}) {
  return (
    <RailSection
      id="dashboard-staff-heading"
      title="Staff"
      href="/admin/users"
      action="Manage staff"
    >
      <CountLedger
        rows={[
          { label: "Active", value: staff.active },
          { label: "MFA enrolled", value: staff.mfa_enrolled },
        ]}
      />
      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-muted">Pending invites</h3>
        {staff.pending_invites.length === 0 ? (
          <p className="text-sm text-muted">No pending invites.</p>
        ) : (
          <ul aria-label="Pending invites" className="divide-y divide-border/60">
            {staff.pending_invites.map((invite) => (
              <li
                key={invite.id}
                className="space-y-1 border-b border-border/60 py-2 text-sm last:border-b-0 last:pb-0"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium break-all">{invite.name}</span>
                  <Badge tone={invite.role === "Admin" ? "info" : "neutral"}>
                    {invite.role}
                  </Badge>
                </div>
                <p className="break-all text-xs text-muted">{invite.email}</p>
                <p className="break-all font-mono text-xs text-muted">
                  {invite.id}
                </p>
                <p className="text-xs text-muted">
                  Expires {formatDateTime(invite.expires_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </RailSection>
  );
}

function ActivityRail({
  activity,
  windowDays,
}: {
  activity: NonNullable<DashboardSummary["activity"]>;
  windowDays: number;
}) {
  return (
    <RailSection id="dashboard-activity-heading" title="Activity">
      <p className="text-xs text-muted">Last {windowDays} days</p>
      <CountLedger
        rows={[
          { label: "Publishes", value: activity.publishes },
          { label: "Edits", value: activity.edits },
          { label: "Contributors", value: activity.contributors },
          {
            label: "Last change",
            value: activity.last_change_at
              ? formatDateTime(activity.last_change_at)
              : "None",
          },
        ]}
      />
    </RailSection>
  );
}

function RecentActivityRail({
  entries,
}: {
  entries: NonNullable<DashboardSummary["recent_activity"]>;
}) {
  return (
    <RailSection
      id="dashboard-recent-heading"
      title="Recent activity"
      href="/admin/audit"
      action="Open audit log"
    >
      {entries.length === 0 ? (
        <p className="text-sm text-muted">No recent activity.</p>
      ) : (
        <ul aria-label="Recent activity" className="divide-y divide-border/60">
          {entries.map((entry) => (
            <li
              key={entry.id}
              className="space-y-1 border-b border-border/60 py-2 text-sm last:border-b-0 last:pb-0"
            >
              <p className="break-words font-medium">{entry.summary}</p>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                <span>{entry.actor ?? NOT_RECORDED}</span>
                <span aria-hidden="true">·</span>
                <time dateTime={entry.created_at} className="tabular-nums">
                  {formatDateTime(entry.created_at)}
                </time>
              </p>
            </li>
          ))}
        </ul>
      )}
    </RailSection>
  );
}

function SessionDetails({
  profile,
  session,
}: {
  profile: AdminProfile;
  session: AdminSession;
}) {
  return (
    <details className="group border-t border-border pt-2">
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-4 py-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        <span>Session details</span>
        <span className="text-xs font-normal text-muted">
          <span className="group-open:hidden">Show</span>
          <span className="hidden group-open:inline">Hide</span>
        </span>
      </summary>
      <dl className="grid gap-x-10 gap-y-5 pb-4 pt-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <dt className="text-xs text-muted">Email</dt>
          <dd className="mt-1 break-all">{profile.email}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Role</dt>
          <dd className="mt-1">{profile.role}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Authenticator enrolled</dt>
          <dd className="mt-1">{formatDateTime(profile.mfa_enrolled_at)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Last sign-in</dt>
          <dd className="mt-1">{formatDateTime(profile.last_sign_in_at)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Session assurance</dt>
          <dd className="mt-1 font-mono text-xs">{session.aal}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Idle session expires</dt>
          <dd className="mt-1 break-all">{formatDateTime(session.idle_expires_at)}</dd>
        </div>
      </dl>
    </details>
  );
}

export function DashboardView({
  data,
  profile,
  session,
}: {
  data: DashboardSummary;
  profile: AdminProfile;
  session: AdminSession;
}) {
  const canManageApprovals = profile.role === "Admin";

  return (
    <main className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4 border-b border-border pb-6">
        <div className="max-w-2xl space-y-2">
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-muted">
            Dashboard
          </p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Today
          </h1>
        </div>
        <div className="text-sm text-muted sm:text-right">
          <p>Data generated {formatDateTime(data.generated_at)}</p>
          <p className="mt-1 text-xs tabular-nums">
            Activity window: {data.window_days} days
          </p>
        </div>
      </header>

      <ContentPipeline pipeline={data.content.pipeline} />

      <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_19rem] xl:gap-12">
        <div className="min-w-0 space-y-10">
          <ContentSection content={data.content} />
          <ApprovalsSection
            approvals={data.approvals}
            canManage={canManageApprovals}
          />
        </div>

        <aside
          aria-label="At a glance"
          className="min-w-0 space-y-8 xl:border-l xl:border-border xl:pl-8"
        >
          <MediaRail media={data.media} />
          {data.enquiries ? (
            <EnquiriesRail enquiries={data.enquiries} />
          ) : null}
          {data.staff ? <StaffRail staff={data.staff} /> : null}
          {data.activity ? (
            <ActivityRail activity={data.activity} windowDays={data.window_days} />
          ) : null}
          {data.recent_activity ? (
            <RecentActivityRail entries={data.recent_activity} />
          ) : null}
        </aside>
      </div>

      <SessionDetails profile={profile} session={session} />
    </main>
  );
}
