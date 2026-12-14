import Link from "next/link";

import type { components } from "@/lib/api/schema";
import { collectionMeta } from "@/lib/admin/collections";

type Dashboard = components["schemas"]["Dashboard"];
type AdminProfile = components["schemas"]["User"];
type AdminSession = components["schemas"]["SessionInfo"];

const dateTimeFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

const dateOnlyFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Europe/London",
});

const londonDateFormatter = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "Europe/London",
});

const LINK_CLASS =
  "inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4 decoration-border hover:decoration-foreground focus-visible:outline-2 focus-visible:outline-offset-2";

const RAIL_LINK_CLASS =
  "inline-flex min-h-11 items-center text-xs font-medium text-muted underline underline-offset-4 decoration-border hover:text-foreground hover:decoration-foreground focus-visible:outline-2 focus-visible:outline-offset-2";

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not recorded";
  }

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Not recorded"
    : dateTimeFormatter.format(date);
}

function formatDate(value: string): string {
  const date = new Date(`${value}T12:00:00Z`);

  return Number.isNaN(date.getTime()) ? value : dateOnlyFormatter.format(date);
}

function plural(count: number, singular: string, pluralForm?: string): string {
  const word = count === 1 ? singular : (pluralForm ?? `${singular}s`);

  return `${count} ${word}`;
}

type AttentionItem = {
  href: string | null;
  count: number;
  label: string;
  status: string;
  action: string;
  note?: string;
  signal?: boolean;
};

function attentionItems(
  data: Dashboard,
  canManageApprovals: boolean,
): AttentionItem[] {
  const days = data.expiry_window_days;
  const items: AttentionItem[] = [
    {
      href: "/admin/content",
      count: data.content.totals.in_review,
      label:
        data.content.totals.in_review === 1
          ? "item in review"
          : "items in review",
      status:
        data.content.totals.in_review === 1
          ? "1 item is in review"
          : `${data.content.totals.in_review} items are in review`,
      action: "Open content",
    },
    {
      href: canManageApprovals ? "/admin/approvals" : null,
      count: data.approvals.expiring_soon,
      label:
        data.approvals.expiring_soon === 1
          ? `approval expiring within ${days} days`
          : `approvals expiring within ${days} days`,
      status:
        data.approvals.expiring_soon === 1
          ? `1 approval is expiring within ${days} days`
          : `${data.approvals.expiring_soon} approvals are expiring within ${days} days`,
      action: "Open approvals",
      note: "An Admin manages approvals.",
      signal: true,
    },
  ];

  if (data.enquiries) {
    items.push({
      href: "/admin/enquiries",
      count: data.enquiries.awaiting_reply,
      label:
        data.enquiries.awaiting_reply === 1
          ? "enquiry awaiting a reply"
          : "enquiries awaiting a reply",
      status:
        data.enquiries.awaiting_reply === 1
          ? "1 enquiry is awaiting a reply"
          : `${data.enquiries.awaiting_reply} enquiries are awaiting a reply`,
      action: "Open enquiries",
      signal: true,
    });
  }

  if (data.staff) {
    items.push({
      href: "/admin/users",
      count: data.staff.pending_invites,
      label:
        data.staff.pending_invites === 1 ? "invite pending" : "invites pending",
      status:
        data.staff.pending_invites === 1
          ? "1 invite is pending"
          : `${data.staff.pending_invites} invites are pending`,
      action: "Open users",
    });
  }

  return items;
}

function statusLine(data: Dashboard, canManageApprovals: boolean): string {
  const waiting = attentionItems(data, canManageApprovals).filter(
    (item) => item.count > 0,
  );

  if (waiting.length === 0) {
    return data.enquiries && data.staff
      ? "All clear across content, approvals, enquiries and invites."
      : "All clear across content and approvals.";
  }

  const parts = waiting.map((item) => item.status);

  return parts.length === 1
    ? `${parts[0]}.`
    : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}.`;
}

function AttentionBand({
  data,
  canManageApprovals,
}: {
  data: Dashboard;
  canManageApprovals: boolean;
}) {
  const items = attentionItems(data, canManageApprovals);
  const total = items.reduce((sum, item) => sum + item.count, 0);
  const clearSentence =
    data.enquiries && data.staff
      ? "Nothing is waiting in review, approvals, enquiries or invites."
      : "Nothing is waiting in review or approvals.";

  return (
    <section
      aria-labelledby="dashboard-attention-heading"
      className="bg-foreground text-background dark:bg-border dark:text-foreground"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 pt-5 sm:px-6">
        <h2
          id="dashboard-attention-heading"
          className="text-sm font-medium text-background/70 dark:text-foreground/70"
        >
          Needs attention
        </h2>
      </div>

      {total === 0 ? (
        <div className="px-5 pb-6 pt-3 sm:px-6">
          <p className="flex items-center gap-2 text-3xl font-semibold tracking-tight">
            <span
              aria-hidden="true"
              className="size-2 rounded-full bg-emerald-400"
            />
            All clear
          </p>
          <p className="mt-2 max-w-xl text-sm text-background/70 dark:text-foreground/70">
            {clearSentence}
          </p>
          <nav
            aria-label="Open a section"
            className="mt-4 flex flex-wrap gap-x-6"
          >
            {items.map((item) =>
              item.href ? (
                <Link
                  key={item.href}
                  href={item.href}
                  className="inline-flex min-h-11 items-center text-sm font-medium underline underline-offset-4 decoration-background/40 hover:decoration-background focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-background dark:decoration-foreground/40 dark:hover:decoration-foreground dark:focus-visible:outline-foreground"
                >
                  {item.action}
                </Link>
              ) : null,
            )}
          </nav>
        </div>
      ) : (
        <div className="mt-4 grid gap-px bg-background/15 sm:grid-cols-2 xl:grid-cols-4 dark:bg-foreground/10">
          {items.map((item) => {
            const body = (
              <>
                <span className="block">
                  <span className="block text-4xl font-semibold leading-none tracking-tight tabular-nums sm:text-5xl">
                    {item.count > 0 ? item.count : "All clear"}
                  </span>
                  <span className="mt-3 flex items-start gap-2 text-sm text-background/75 dark:text-foreground/75">
                    {item.signal && item.count > 0 ? (
                      <span
                        aria-hidden="true"
                        className="mt-1.5 size-1.5 shrink-0 rounded-full bg-amber-400"
                      />
                    ) : null}
                    {item.label}
                  </span>
                </span>
                <span
                  className={
                    item.href
                      ? "text-xs font-medium underline underline-offset-4 decoration-background/30 group-hover:decoration-background dark:decoration-foreground/30 dark:group-hover:decoration-foreground"
                      : "text-xs text-background/60 dark:text-foreground/60"
                  }
                >
                  {item.href ? item.action : item.note}
                </span>
              </>
            );

            return item.href ? (
              <Link
                key={item.href}
                href={item.href}
                aria-label={
                  item.count > 0
                    ? `${item.count} ${item.label}. ${item.action}.`
                    : `All clear. ${item.label}. ${item.action}.`
                }
                className="group flex flex-col justify-between gap-8 bg-foreground p-5 hover:bg-stone-800 focus-visible:outline-2 focus-visible:outline-offset-[-4px] focus-visible:outline-background sm:p-6 dark:bg-border dark:hover:bg-stone-700 dark:focus-visible:outline-foreground"
              >
                {body}
              </Link>
            ) : (
              <div
                key={item.label}
                className="flex flex-col justify-between gap-8 bg-foreground p-5 sm:p-6 dark:bg-border"
              >
                {body}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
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

function ContentLedger({ content }: { content: Dashboard["content"] }) {
  const { totals, collections } = content;

  return (
    <section aria-labelledby="dashboard-content-heading" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2
            id="dashboard-content-heading"
            className="text-lg font-semibold tracking-tight"
          >
            Content
          </h2>
          <p className="mt-1 text-sm text-muted">
            {plural(totals.items, "item")} across{" "}
            {plural(collections.length, "collection")}, with{" "}
            {plural(totals.draft, "draft")} and {totals.in_review} in review.
          </p>
        </div>
        <Link href="/admin/content" className={LINK_CLASS}>
          All content
        </Link>
      </div>

      {collections.length === 0 ? (
        <p className="border-t border-border py-4 text-sm text-muted">
          No collections yet.
        </p>
      ) : (
        <table className="w-full border-collapse text-sm max-md:block">
          <caption className="sr-only">Content by collection</caption>
          <thead className="border-b border-border text-left text-xs text-muted max-md:hidden">
            <tr>
              <th scope="col" className="py-2 pr-4 font-medium">
                Collection
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                Draft
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                In review
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                Published
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                Unpublished
              </th>
              <th scope="col" className="py-2 pl-2 text-right font-medium">
                Total
              </th>
            </tr>
          </thead>
          <tbody className="max-md:block">
            {collections.map((counts) => {
              const meta = collectionMeta(counts.collection);

              return (
                <tr
                  key={counts.collection}
                  className="border-b border-border/70 max-md:block max-md:py-3"
                >
                  <th
                    scope="row"
                    className="pr-4 text-left font-normal max-md:block max-md:py-0"
                  >
                    <Link
                      href={`/admin/content/${counts.collection}`}
                      className="inline-flex min-h-11 items-center font-medium underline-offset-4 hover:underline focus-visible:underline"
                    >
                      {meta.label}
                    </Link>
                    {meta.fixed ? (
                      <span className="ml-2 text-xs text-muted">Fixed</span>
                    ) : null}
                  </th>
                  <CountCell label="Draft" value={counts.draft} />
                  <CountCell label="In review" value={counts.in_review} />
                  <CountCell label="Published" value={counts.published} />
                  <CountCell label="Unpublished" value={counts.unpublished} />
                  <CountCell label="Total" value={counts.items} emphasis />
                </tr>
              );
            })}
          </tbody>
          <tfoot className="max-md:block">
            <tr className="border-t-2 border-foreground/80 max-md:block max-md:py-3">
              <th
                scope="row"
                className="py-3 pr-4 text-left font-semibold max-md:block max-md:py-0"
              >
                All collections
              </th>
              <CountCell label="Draft" value={totals.draft} emphasis />
              <CountCell label="In review" value={totals.in_review} emphasis />
              <CountCell label="Published" value={totals.published} emphasis />
              <CountCell
                label="Unpublished"
                value={totals.unpublished}
                emphasis
              />
              <CountCell label="Total" value={totals.items} emphasis />
            </tr>
          </tfoot>
        </table>
      )}
    </section>
  );
}

function ApprovalsStrip({
  approvals,
  days,
  canManage,
}: {
  approvals: Dashboard["approvals"];
  days: number;
  canManage: boolean;
}) {
  return (
    <section aria-labelledby="dashboard-approvals-heading" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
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

      <p className="text-sm text-muted tabular-nums">
        {approvals.active} active, {approvals.expiring_soon} expiring within{" "}
        {days} days, {approvals.expired} expired.
      </p>

      {approvals.expiring.length > 0 ? (
        <ul className="divide-y divide-border/70 border-y border-border">
          {approvals.expiring.map((approval) => (
            <li
              key={approval.id}
              className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3 text-sm"
            >
              <span>
                <span className="font-medium">{approval.title}</span>{" "}
                <span className="text-muted">
                  {approval.kind === "project" ? "Project" : "Proof item"}
                </span>
              </span>
              <time
                dateTime={approval.expires_on}
                className="text-muted tabular-nums"
              >
                Expires {formatDate(approval.expires_on)}
              </time>
            </li>
          ))}
        </ul>
      ) : (
        <p className="border-t border-border py-3 text-sm text-muted">
          No approvals expire within {days} days.
        </p>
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
  href: string;
  action: string;
  children: React.ReactNode;
}) {
  return (
    <section
      aria-labelledby={id}
      className="border-t border-border pt-6 first:border-t-0 first:pt-0"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={id} className="text-sm font-semibold tracking-tight">
          {title}
        </h2>
        <Link href={href} className={RAIL_LINK_CLASS}>
          {action}
        </Link>
      </div>
      <div className="mt-2 space-y-3">{children}</div>
    </section>
  );
}

function CountLedger({
  rows,
}: {
  rows: { label: string; value: number }[];
}) {
  return (
    <dl className="text-sm">
      {rows.map((row) => (
        <div
          key={row.label}
          className="flex items-baseline justify-between gap-4 border-b border-border/60 py-1.5 last:border-b-0"
        >
          <dt className="text-muted">{row.label}</dt>
          <dd className="font-medium tabular-nums">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function EnquiriesRail({
  enquiries,
}: {
  enquiries: NonNullable<Dashboard["enquiries"]>;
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
          { label: "New", value: enquiries.new },
          { label: "In progress", value: enquiries.in_progress },
          { label: "Closed", value: enquiries.closed },
          { label: "Awaiting reply", value: enquiries.awaiting_reply },
        ]}
      />

      {enquiries.latest.length > 0 ? (
        <ul className="divide-y divide-border/60">
          {enquiries.latest.map((enquiry) => (
            <li key={enquiry.id}>
              <Link
                href={`/admin/enquiries/${enquiry.id}`}
                className="flex min-h-11 flex-col justify-center gap-0.5 py-2 focus-visible:outline-2 focus-visible:outline-offset-2"
              >
                <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <span className="text-sm font-medium">{enquiry.status}</span>
                  <span className="text-xs text-muted tabular-nums">
                    {formatDateTime(enquiry.created_at)}
                  </span>
                </span>
                <span
                  className={`text-xs ${
                    enquiry.first_replied_at
                      ? "text-muted"
                      : "text-amber-700 dark:text-amber-300"
                  }`}
                >
                  {enquiry.first_replied_at
                    ? `Replied ${formatDateTime(enquiry.first_replied_at)}`
                    : "No reply yet"}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">No enquiries yet.</p>
      )}
    </RailSection>
  );
}

function AuditRail({
  audit,
}: {
  audit: NonNullable<Dashboard["audit"]>;
}) {
  return (
    <RailSection
      id="dashboard-audit-heading"
      title="Recent audit"
      href="/admin/audit"
      action="Open audit log"
    >
      {audit.last_entry_at ? (
        <p className="text-xs text-muted">
          Last entry{" "}
          <time
            dateTime={audit.last_entry_at}
            className="tabular-nums text-foreground"
          >
            {formatDateTime(audit.last_entry_at)}
          </time>
        </p>
      ) : null}

      {audit.latest.length > 0 ? (
        <ul className="space-y-2">
          {audit.latest.map((entry) => (
            <li
              key={entry.id}
              className="flex items-start justify-between gap-3 border-b border-border/60 pb-2 text-sm last:border-b-0 last:pb-0"
            >
              <span className="min-w-0">
                <span className="block truncate font-mono text-xs">
                  {entry.action}
                </span>
                <span className="block text-xs text-muted">
                  {entry.entity_type}
                </span>
              </span>
              <time
                dateTime={entry.created_at}
                className="shrink-0 text-xs text-muted tabular-nums"
              >
                {formatDateTime(entry.created_at)}
              </time>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">No audit entries.</p>
      )}
    </RailSection>
  );
}

function MediaRail({ media }: { media: Dashboard["media"] }) {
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
          { label: "Public", value: media.public },
          { label: "Private", value: media.private },
        ]}
      />
    </RailSection>
  );
}

function StaffRail({ staff }: { staff: NonNullable<Dashboard["staff"]> }) {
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
          { label: "Admins", value: staff.admins },
          { label: "Editors", value: staff.editors },
          { label: "Pending invites", value: staff.pending_invites },
        ]}
      />
      <p
        className={`text-xs ${
          staff.expiring_invites > 0
            ? "text-amber-700 dark:text-amber-300"
            : "text-muted"
        }`}
      >
        {staff.expiring_invites > 0
          ? `${plural(staff.expiring_invites, "invite")} ${
              staff.expiring_invites === 1 ? "expires" : "expire"
            } within 48 hours.`
          : "No invites expire within 48 hours."}
      </p>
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
          <dd className="mt-1">{formatDateTime(session.idle_expires_at)}</dd>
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
  data: Dashboard;
  profile: AdminProfile;
  session: AdminSession;
}) {
  const canManageApprovals = profile.role === "Admin";

  return (
    <main className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4 border-b border-border pb-6">
        <div className="max-w-2xl space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Today
          </h1>
          <p className="text-sm text-muted">
            {statusLine(data, canManageApprovals)}
          </p>
        </div>
        <div className="text-sm text-muted sm:text-right">
          <p>{londonDateFormatter.format(new Date())}</p>
          <p className="mt-1 text-xs tabular-nums">
            Data generated {formatDateTime(data.generated_at)}
          </p>
        </div>
      </header>

      <AttentionBand
        data={data}
        canManageApprovals={canManageApprovals}
      />

      <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_19rem] xl:gap-12">
        <div className="min-w-0 space-y-10">
          <ContentLedger content={data.content} />
          <ApprovalsStrip
            approvals={data.approvals}
            days={data.expiry_window_days}
            canManage={canManageApprovals}
          />
        </div>

        <aside aria-label="At a glance" className="space-y-8 xl:border-l xl:border-border xl:pl-8">
          {data.enquiries ? (
            <EnquiriesRail enquiries={data.enquiries} />
          ) : null}
          {data.audit ? <AuditRail audit={data.audit} /> : null}
          <MediaRail media={data.media} />
          {data.staff ? <StaffRail staff={data.staff} /> : null}
        </aside>
      </div>

      <SessionDetails profile={profile} session={session} />
    </main>
  );
}
