// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: {
    href: string;
    children: ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

import { DashboardView } from "@/components/admin/dashboard-view";
import type { components } from "@/lib/api/schema";
import { TEST_ADMIN, TEST_EDITOR, dashboardSummary } from "@/test/admin";
import { render, screen, within } from "@/test/react";

const session: components["schemas"]["SessionInfo"] = {
  session_id: TEST_ADMIN.id,
  aal: "aal2",
  idle_expires_at: "2026-12-16T00:00:00Z",
  token_expires_at: "2026-12-15T13:00:00Z",
};

describe("admin dashboard view", () => {
  it("renders the Admin overview, pipeline, content rows, review queue, approvals and media", () => {
    render(
      <DashboardView data={dashboardSummary()} profile={TEST_ADMIN} session={session} />,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: "Today" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Data generated\s+15 Dec 2026, 12:00/),
    ).toBeInTheDocument();
    expect(screen.getByText("Activity window: 30 days")).toBeInTheDocument();

    const pipeline = screen.getByRole("region", { name: "Content pipeline" });
    expect(within(pipeline).getByText("Draft")).toBeInTheDocument();
    expect(within(pipeline).getByText("In review")).toBeInTheDocument();
    expect(within(pipeline).getByText("Unpublished changes")).toBeInTheDocument();
    expect(within(pipeline).getByText("Published")).toBeInTheDocument();
    expect(within(pipeline).getByText("Total")).toBeInTheDocument();
    for (const value of ["4", "2", "3", "9", "18"]) {
      expect(within(pipeline).getByText(value)).toBeInTheDocument();
    }

    const content = screen.getByRole("region", { name: "Content" });
    expect(within(content).getByRole("link", { name: "All content" })).toHaveAttribute(
      "href",
      "/admin/content",
    );

    const table = within(content).getByRole("table", { name: "Content by section" });
    const bodyRows = within(table).getAllByRole("row").slice(1);
    expect(bodyRows).toHaveLength(6);
    expect(
      bodyRows.map((row) => within(row).getByRole("link").textContent),
    ).toEqual([
      "Page sections",
      "Services",
      "Projects",
      "Proof items",
      "FAQs",
      "Legal pages",
    ]);
    expect(
      bodyRows.map((row) => within(row).getByRole("link").getAttribute("href")),
    ).toEqual([
      "/admin/content/page-sections",
      "/admin/content/services",
      "/admin/content/projects",
      "/admin/content/proof-items",
      "/admin/content/faqs",
      "/admin/content/legal-pages",
    ]);
    expect(within(bodyRows[0]!).getByText("6")).toBeInTheDocument();
    expect(within(bodyRows[0]!).getByText("2")).toBeInTheDocument();
    expect(within(bodyRows[4]!).getByText("3")).toBeInTheDocument();
    expect(within(bodyRows[4]!).getByText("1")).toBeInTheDocument();

    expect(
      within(content).getByRole("heading", { name: "Review queue" }),
    ).toBeInTheDocument();
    expect(within(content).getByText(/Total 9.*showing the newest 2/)).toBeInTheDocument();

    const queue = within(content).getByRole("list", { name: "Review queue" });
    const queueItems = within(queue).getAllByRole("listitem");
    expect(queueItems).toHaveLength(2);
    expect(
      within(queueItems[0]!).getByRole("link", { name: "Brand strategy" }),
    ).toHaveAttribute("href", "/admin/content/services/d1234567-89ab-7cde-8f01-23456789abcd");
    expect(within(queueItems[0]!).getByText("In review")).toBeInTheDocument();
    expect(within(queueItems[0]!).getByText("Service")).toBeInTheDocument();
    expect(within(queueItems[0]!).getByText("Alex Admin")).toBeInTheDocument();
    expect(within(queueItems[0]!).getByText("15 Dec 2026, 10:30")).toBeInTheDocument();

    expect(
      within(queueItems[1]!).getByRole("link", { name: "Discovery" }),
    ).toHaveAttribute(
      "href",
      "/admin/content/service-categories/e1234567-89ab-7cde-8f01-23456789abcd",
    );
    expect(within(queueItems[1]!).getByText("Draft")).toBeInTheDocument();
    expect(within(queueItems[1]!).getByText("Not recorded")).toBeInTheDocument();
    expect(within(queueItems[1]!).getByText("14 Dec 2026, 09:00")).toBeInTheDocument();

    const approvals = screen.getByRole("region", { name: "Approvals" });
    expect(
      within(approvals).getByRole("link", { name: "All approvals" }),
    ).toHaveAttribute("href", "/admin/approvals");
    expect(within(approvals).getByText("3 active")).toBeInTheDocument();
    expect(
      within(approvals).getByText("Next expiry: 18 Dec 2026"),
    ).toBeInTheDocument();

    const expiring = within(approvals).getByRole("list", {
      name: "Expiring approvals",
    });
    const approvalRows = within(expiring).getAllByRole("listitem");
    expect(approvalRows).toHaveLength(2);

    expect(
      within(approvalRows[0]!).getByRole("link", { name: "Example project" }),
    ).toHaveAttribute(
      "href",
      "/admin/content/projects/81234567-89ab-7cde-8f01-23456789abcd",
    );
    expect(within(approvalRows[0]!).getByText("Project approval")).toBeInTheDocument();
    expect(within(approvalRows[0]!).getByText("18 Dec 2026")).toBeInTheDocument();
    expect(within(approvalRows[0]!).getByText("3 days left")).toBeInTheDocument();

    expect(
      within(approvalRows[1]!).getByRole("link", { name: "Testimonial" }),
    ).toHaveAttribute(
      "href",
      "/admin/content/proof-items/91234567-89ab-7cde-8f01-23456789abcd",
    );
    expect(within(approvalRows[1]!).getByText("Proof approval")).toBeInTheDocument();
    expect(within(approvalRows[1]!).getByText("29 Dec 2026")).toBeInTheDocument();
    expect(within(approvalRows[1]!).getByText("14 days left")).toBeInTheDocument();

    const media = screen.getByRole("region", { name: "Media" });
    expect(
      within(media).getByRole("link", { name: "Open media library" }),
    ).toHaveAttribute("href", "/admin/media");
    expect(within(media).getByText("7")).toBeInTheDocument();
    expect(within(media).getByText("2")).toBeInTheDocument();

    expect(screen.getByText("Session details")).toBeInTheDocument();
    expect(screen.getByText("admin@example.org")).toBeInTheDocument();
    expect(screen.getByText("aal2")).toBeInTheDocument();
  });

  it("renders the Admin-only enquiries, staff, activity and recent activity blocks", () => {
    render(
      <DashboardView data={dashboardSummary()} profile={TEST_ADMIN} session={session} />,
    );

    const enquiries = screen.getByRole("region", { name: "Enquiries" });
    expect(
      within(enquiries).getByRole("link", { name: "All enquiries" }),
    ).toHaveAttribute("href", "/admin/enquiries");
    expect(within(enquiries).getByText("Total")).toBeInTheDocument();
    expect(within(enquiries).getByText("12")).toBeInTheDocument();
    expect(within(enquiries).getByText("New")).toBeInTheDocument();
    expect(within(enquiries).getByText("2")).toBeInTheDocument();
    expect(within(enquiries).getByText("In progress")).toBeInTheDocument();
    expect(within(enquiries).getByText("3")).toBeInTheDocument();
    expect(within(enquiries).getByText("Closed")).toBeInTheDocument();
    expect(within(enquiries).getByText("7")).toBeInTheDocument();
    expect(within(enquiries).getByText("Oldest unanswered")).toBeInTheDocument();
    expect(within(enquiries).getByText("4 days")).toBeInTheDocument();

    const staff = screen.getByRole("region", { name: "Staff" });
    expect(
      within(staff).getByRole("link", { name: "Manage staff" }),
    ).toHaveAttribute("href", "/admin/users");
    expect(within(staff).getByText("Active")).toBeInTheDocument();
    expect(within(staff).getByText("4")).toBeInTheDocument();
    expect(within(staff).getByText("MFA enrolled")).toBeInTheDocument();
    expect(within(staff).getByText("3")).toBeInTheDocument();
    expect(within(staff).getByText("Pending invites")).toBeInTheDocument();

    const invites = within(staff).getByRole("list", { name: "Pending invites" });
    const invite = within(invites).getByRole("listitem");
    expect(within(invite).getByText("New Staff")).toBeInTheDocument();
    expect(within(invite).getByText("new.staff@example.org")).toBeInTheDocument();
    expect(within(invite).getByText("Editor")).toBeInTheDocument();
    expect(within(invite).getByText("a1234567-89ab-7cde-8f01-23456789abcd")).toBeInTheDocument();
    expect(within(invite).getByText("Expires 22 Dec 2026, 10:00")).toBeInTheDocument();

    const activity = screen.getByRole("region", { name: "Activity" });
    expect(within(activity).getByText("Last 30 days")).toBeInTheDocument();
    expect(within(activity).getByText("Publishes")).toBeInTheDocument();
    expect(within(activity).getByText("5")).toBeInTheDocument();
    expect(within(activity).getByText("Edits")).toBeInTheDocument();
    expect(within(activity).getByText("9")).toBeInTheDocument();
    expect(within(activity).getByText("Contributors")).toBeInTheDocument();
    expect(within(activity).getByText("3")).toBeInTheDocument();
    expect(within(activity).getByText("Last change")).toBeInTheDocument();
    expect(within(activity).getByText("15 Dec 2026, 11:45")).toBeInTheDocument();

    const recent = screen.getByRole("region", { name: "Recent activity" });
    expect(
      within(recent).getByRole("link", { name: "Open audit log" }),
    ).toHaveAttribute("href", "/admin/audit");
    const recentItems = within(recent).getByRole("list", { name: "Recent activity" });
    const entries = within(recentItems).getAllByRole("listitem");
    expect(entries).toHaveLength(2);
    expect(within(entries[0]!).getByText("Version published.")).toBeInTheDocument();
    expect(within(entries[0]!).getByText("Alex Admin")).toBeInTheDocument();
    expect(within(entries[0]!).getByText("15 Dec 2026, 11:45")).toBeInTheDocument();
    expect(
      within(entries[1]!).getByText("Media metadata updated."),
    ).toBeInTheDocument();
    expect(within(entries[1]!).getByText("Not recorded")).toBeInTheDocument();
    expect(within(entries[1]!).getByText("14 Dec 2026, 16:20")).toBeInTheDocument();
  });

  it("does not render Admin-only blocks for an Editor when they are null", () => {
    render(
      <DashboardView
        data={dashboardSummary({
          enquiries: null,
          staff: null,
          activity: null,
          recent_activity: null,
        })}
        profile={TEST_EDITOR}
        session={{ ...session, session_id: TEST_EDITOR.id }}
      />,
    );

    for (const name of ["Content pipeline", "Content", "Approvals", "Media"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }

    for (const name of ["Enquiries", "Staff", "Activity", "Recent activity"]) {
      expect(
        screen.queryByRole("heading", { name }),
      ).not.toBeInTheDocument();
      expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
    }

    expect(screen.queryByRole("link", { name: "All enquiries" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Manage staff" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Open audit log" })).toBeNull();
    expect(screen.queryByText("Oldest unanswered")).toBeNull();
    expect(screen.queryByText("Pending invites")).toBeNull();
    expect(screen.queryByText("new.staff@example.org")).toBeNull();
    expect(screen.queryByText("Last 30 days")).toBeNull();
    expect(screen.queryByText("Version published.")).toBeNull();

    expect(screen.queryByRole("link", { name: "All approvals" })).toBeNull();
    expect(screen.getByText("Admin-managed")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Open media library" }),
    ).toHaveAttribute("href", "/admin/media");
  });

  it("renders explicit empty states and null fallbacks for the Admin blocks", () => {
    const base = dashboardSummary();

    render(
      <DashboardView
        data={dashboardSummary({
          content: {
            ...base.content,
            review_queue: { total: 0, items: [] },
          },
          approvals: { active: 0, next_expiry: null, expiring: [] },
          enquiries: {
            total: 0,
            new: 0,
            in_progress: 0,
            closed: 0,
            oldest_unanswered_days: null,
          },
          staff: { active: 2, mfa_enrolled: 2, pending_invites: [] },
          activity: {
            publishes: 0,
            edits: 0,
            contributors: 0,
            last_change_at: null,
          },
          recent_activity: [],
        })}
        profile={TEST_ADMIN}
        session={session}
      />,
    );

    expect(
      screen.getByText("No items are in the review queue."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No approvals expire within 14 days."),
    ).toBeInTheDocument();

    const approvals = screen.getByRole("region", { name: "Approvals" });
    expect(
      within(approvals).getByText("Next expiry: None"),
    ).toBeInTheDocument();

    const enquiries = screen.getByRole("region", { name: "Enquiries" });
    expect(within(enquiries).getByText("Oldest unanswered")).toBeInTheDocument();
    expect(within(enquiries).getByText("None")).toBeInTheDocument();

    const staff = screen.getByRole("region", { name: "Staff" });
    expect(within(staff).getByText("No pending invites.")).toBeInTheDocument();

    const activity = screen.getByRole("region", { name: "Activity" });
    expect(within(activity).getByText("Last change")).toBeInTheDocument();
    expect(within(activity).getByText("None")).toBeInTheDocument();

    const recent = screen.getByRole("region", { name: "Recent activity" });
    expect(within(recent).getByText("No recent activity.")).toBeInTheDocument();
  });

  it("falls back to Untitled for an empty review queue item title", () => {
    const base = dashboardSummary();

    render(
      <DashboardView
        data={dashboardSummary({
          content: {
            ...base.content,
            review_queue: {
              total: 1,
              items: [
                {
                  id: "f1234567-89ab-7cde-8f01-23456789abcd",
                  title: "",
                  collection: "faqs",
                  href: "/faqs",
                  status: "draft",
                  section: "FAQ",
                  owner: null,
                  updated_at: "2026-12-15T10:00:00Z",
                },
              ],
            },
          },
        })}
        profile={TEST_ADMIN}
        session={session}
      />,
    );

    const queue = screen.getByRole("list", { name: "Review queue" });
    expect(within(queue).getByRole("link", { name: "Untitled" })).toHaveAttribute(
      "href",
      "/admin/content/faqs/f1234567-89ab-7cde-8f01-23456789abcd",
    );
  });

  it("shows the uncapped review queue total when the items are capped at 50", () => {
    const base = dashboardSummary();
    const items = Array.from({ length: 50 }, (_, index) => ({
      id: `00000000-0000-0000-0000-${String(index).padStart(12, "0")}`,
      title: `Queue item ${index + 1}`,
      collection: "faqs" as const,
      href: "/faqs",
      status: "draft" as const,
      section: "FAQ",
      owner: null,
      updated_at: "2026-12-15T10:00:00Z",
    }));

    render(
      <DashboardView
        data={dashboardSummary({
          content: {
            ...base.content,
            review_queue: { total: 53, items },
          },
        })}
        profile={TEST_ADMIN}
        session={session}
      />,
    );

    expect(
      screen.getByText("Total 53 · showing the newest 50"),
    ).toBeInTheDocument();
    const queue = screen.getByRole("list", { name: "Review queue" });
    expect(within(queue).getAllByRole("listitem")).toHaveLength(50);
    expect(
      within(queue).getByRole("link", { name: "Queue item 50" }),
    ).toHaveAttribute(
      "href",
      "/admin/content/faqs/00000000-0000-0000-0000-000000000049",
    );
  });
});
