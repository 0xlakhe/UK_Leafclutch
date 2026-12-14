// @vitest-environment jsdom

import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getAdminAccess: vi.fn(),
  redirect: vi.fn(),
  loadDashboard: vi.fn(),
  loadMediaList: vi.fn(),
  loadEnquiryList: vi.fn(),
  loadApprovalList: vi.fn(),
  loadStaffList: vi.fn(),
  loadAuditList: vi.fn(),
  fetch: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  redirect: mocks.redirect,
}));

vi.mock("@/lib/admin/access", () => ({
  getAdminAccess: mocks.getAdminAccess,
}));

vi.mock("@/lib/admin/service-data", () => ({
  loadDashboard: mocks.loadDashboard,
  loadMediaList: mocks.loadMediaList,
  loadEnquiryList: mocks.loadEnquiryList,
  loadApprovalList: mocks.loadApprovalList,
  loadStaffList: mocks.loadStaffList,
  loadAuditList: mocks.loadAuditList,
}));

import { render, screen, within } from "@/test/react";
import {
  dashboard,
  ENQUIRY_ID,
  TEST_ADMIN,
  TEST_EDITOR,
} from "@/test/admin";
import AdminHomePage from "./page";

function access(role: "Admin" | "Editor") {
  return {
    ok: true as const,
    profile: role === "Admin" ? TEST_ADMIN : TEST_EDITOR,
    session: {
      session_id: TEST_ADMIN.id,
      aal: "aal2" as const,
      idle_expires_at: "2026-11-29T21:00:00Z",
      token_expires_at: "2026-11-29T11:00:00Z",
    },
    client: {},
  };
}

function attention() {
  return screen.getByRole("region", { name: "Needs attention" });
}

function expectOneDashboardRead() {
  expect(mocks.loadDashboard).toHaveBeenCalledTimes(1);
  expect(mocks.loadMediaList).not.toHaveBeenCalled();
  expect(mocks.loadEnquiryList).not.toHaveBeenCalled();
  expect(mocks.loadApprovalList).not.toHaveBeenCalled();
  expect(mocks.loadStaffList).not.toHaveBeenCalled();
  expect(mocks.loadAuditList).not.toHaveBeenCalled();
  expect(mocks.fetch).not.toHaveBeenCalled();
}

describe("admin dashboard page", () => {
  beforeEach(() => {
    for (const mock of Object.values(mocks)) {
      mock.mockClear();
    }

    vi.stubGlobal("fetch", mocks.fetch);
  });

  it("renders the Admin workbench from one dashboard call with no other reads", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.loadDashboard.mockResolvedValue({ ok: true, data: dashboard() });

    render(await AdminHomePage());

    expectOneDashboardRead();
    expect(
      screen.getByRole("heading", { level: 1, name: "Today" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/2 items are in review/)).toBeInTheDocument();
    expect(screen.getByText(/Data generated 28 Nov 2026, 12:00/)).toBeInTheDocument();

    const band = within(attention());
    expect(
      band.getByRole("link", { name: /2 items in review/i }),
    ).toHaveAttribute("href", "/admin/content");
    expect(
      band.getByRole("link", { name: /1 approval expiring within 30 days/i }),
    ).toHaveAttribute("href", "/admin/approvals");
    expect(
      band.getByRole("link", { name: /2 enquiries awaiting a reply/i }),
    ).toHaveAttribute("href", "/admin/enquiries");
    expect(
      band.getByRole("link", { name: /3 invites pending/i }),
    ).toHaveAttribute("href", "/admin/users");

    const table = screen.getByRole("table", {
      name: "Content by collection",
    });

    expect(
      within(table).getByRole("columnheader", { name: "In review" }),
    ).toBeInTheDocument();
    expect(
      within(table).getByRole("columnheader", { name: "Unpublished" }),
    ).toBeInTheDocument();

    const faqRow = within(table).getByRole("row", { name: /FAQs/ });
    expect(within(faqRow).getByRole("link", { name: "FAQs" })).toHaveAttribute(
      "href",
      "/admin/content/faqs",
    );

    const faqCells = within(faqRow).getAllByRole("cell");
    expect(faqCells[0]).toHaveTextContent(/Draft\s*2/);
    expect(faqCells[1]).toHaveTextContent(/In review\s*2/);
    expect(faqCells[2]).toHaveTextContent(/Published\s*2/);
    expect(faqCells[3]).toHaveTextContent(/Unpublished\s*2/);
    expect(faqCells[4]).toHaveTextContent(/Total\s*4/);

    expect(
      within(table).getByRole("link", { name: "Services" }),
    ).toHaveAttribute("href", "/admin/content/services");

    const totalsRow = within(table).getByRole("row", {
      name: /All collections/,
    });
    const totalCells = within(totalsRow).getAllByRole("cell");
    expect(totalCells[0]).toHaveTextContent(/Draft\s*6/);
    expect(totalCells[1]).toHaveTextContent(/In review\s*2/);
    expect(totalCells[2]).toHaveTextContent(/Published\s*9/);
    expect(totalCells[3]).toHaveTextContent(/Unpublished\s*12/);
    expect(totalCells[4]).toHaveTextContent(/Total\s*21/);

    const approvals = screen.getByRole("region", { name: "Approvals" });
    expect(within(approvals).getByText("Example project")).toBeInTheDocument();
    expect(within(approvals).getByText(/10 Dec 2026/)).toBeInTheDocument();
    expect(
      within(approvals).getByText(/1 expiring within 30 days/),
    ).toBeInTheDocument();

    const media = screen.getByRole("region", { name: "Media" });
    expect(within(media).getByText("Total")).toBeInTheDocument();
    expect(within(media).getByText("7")).toBeInTheDocument();

    const enquiries = screen.getByRole("region", { name: "Enquiries" });
    expect(within(enquiries).getByText("Awaiting reply")).toBeInTheDocument();
    expect(
      within(enquiries).getByRole("link", { name: /New/ }),
    ).toHaveAttribute("href", `/admin/enquiries/${ENQUIRY_ID}`);

    const staff = screen.getByRole("region", { name: "Staff" });
    expect(within(staff).getByText("Pending invites")).toBeInTheDocument();
    expect(within(staff).getByText("3")).toBeInTheDocument();

    const audit = screen.getByRole("region", { name: "Recent audit" });
    expect(within(audit).getByText("content.publish")).toBeInTheDocument();
    expect(within(audit).getByText(/Last entry/)).toBeInTheDocument();

    expect(screen.getByText("Session details")).toBeInTheDocument();
    expect(screen.getByText("admin@example.org")).toBeInTheDocument();
    expect(screen.getByText("aal2")).toBeInTheDocument();
  });

  it("renders only content, approvals and media for an Editor", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));
    mocks.loadDashboard.mockResolvedValue({
      ok: true,
      data: dashboard({ enquiries: null, staff: null, audit: null }),
    });

    render(await AdminHomePage());

    expectOneDashboardRead();
    expect(
      screen.getByRole("heading", { name: "Content" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Approvals" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Media" })).toBeInTheDocument();

    expect(
      screen.queryByRole("region", { name: "Enquiries" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Staff" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Recent audit" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Awaiting reply")).not.toBeInTheDocument();

    const band = within(attention());
    expect(
      band.getByRole("link", { name: /2 items in review/i }),
    ).toBeInTheDocument();
    expect(
      band.queryByRole("link", { name: /approval/i }),
    ).not.toBeInTheDocument();
    expect(
      band.getByText(/approval expiring within 30 days/i),
    ).toBeInTheDocument();
    expect(
      band.getByText("An Admin manages approvals."),
    ).toBeInTheDocument();
    expect(
      band.queryByRole("link", { name: /enquiries/i }),
    ).not.toBeInTheDocument();
    expect(
      band.queryByRole("link", { name: /invites/i }),
    ).not.toBeInTheDocument();

    expect(
      screen.queryByRole("link", { name: "All approvals" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Admin-managed")).toBeInTheDocument();

    expect(screen.getByText("editor@example.org")).toBeInTheDocument();
    expect(screen.getByText("Editor")).toBeInTheDocument();
  });

  it("reflects live attention counts in the band and status line", async () => {
    const base = dashboard();

    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.loadDashboard.mockResolvedValue({
      ok: true,
      data: dashboard({
        content: {
          ...base.content,
          totals: { ...base.content.totals, in_review: 5 },
        },
        approvals: { ...base.approvals, expiring_soon: 4 },
        enquiries: { ...base.enquiries!, awaiting_reply: 7 },
        staff: { ...base.staff!, pending_invites: 2 },
      }),
    });

    render(await AdminHomePage());

    expectOneDashboardRead();

    const band = within(attention());
    expect(
      band.getByRole("link", { name: /5 items in review/i }),
    ).toBeInTheDocument();
    expect(
      band.getByRole("link", { name: /4 approvals expiring within 30 days/i }),
    ).toBeInTheDocument();
    expect(
      band.getByRole("link", { name: /7 enquiries awaiting a reply/i }),
    ).toBeInTheDocument();
    expect(
      band.getByRole("link", { name: /2 invites pending/i }),
    ).toBeInTheDocument();

    expect(screen.getByText(/5 items are in review/)).toBeInTheDocument();
    expect(
      screen.getByText(/4 approvals are expiring within 30 days/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/7 enquiries are awaiting a reply/),
    ).toBeInTheDocument();
    expect(screen.getByText(/2 invites are pending/)).toBeInTheDocument();
  });

  it("shows an all-clear band and plain empty states when nothing is waiting", async () => {
    const base = dashboard();

    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.loadDashboard.mockResolvedValue({
      ok: true,
      data: dashboard({
        content: {
          totals: {
            items: 0,
            draft: 0,
            in_review: 0,
            published: 0,
            unpublished: 0,
          },
          collections: base.content.collections.map((counts) => ({
            ...counts,
            items: 0,
            draft: 0,
            in_review: 0,
            published: 0,
            unpublished: 0,
          })),
        },
        approvals: {
          active: 0,
          expiring_soon: 0,
          expired: 0,
          expiring: [],
        },
        enquiries: {
          new: 0,
          in_progress: 0,
          closed: 0,
          awaiting_reply: 0,
          latest: [],
        },
        staff: {
          active: 0,
          admins: 0,
          editors: 0,
          pending_invites: 0,
          expiring_invites: 0,
        },
        audit: { last_entry_at: null, latest: [] },
      }),
    });

    render(await AdminHomePage());

    expectOneDashboardRead();

    const band = within(attention());
    expect(band.getByText("All clear")).toBeInTheDocument();
    expect(band.queryByText("0")).not.toBeInTheDocument();
    expect(band.getByRole("link", { name: "Open content" })).toBeInTheDocument();
    expect(
      band.getByRole("link", { name: "Open approvals" }),
    ).toBeInTheDocument();
    expect(
      band.getByRole("link", { name: "Open enquiries" }),
    ).toBeInTheDocument();
    expect(band.getByRole("link", { name: "Open users" })).toBeInTheDocument();

    expect(
      screen.getByText(
        /All clear across content, approvals, enquiries and invites/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No approvals expire within 30 days."),
    ).toBeInTheDocument();
    expect(screen.getByText("No enquiries yet.")).toBeInTheDocument();
    expect(screen.getByText("No audit entries.")).toBeInTheDocument();
  });
});
