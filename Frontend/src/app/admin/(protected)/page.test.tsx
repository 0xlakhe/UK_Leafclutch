// @vitest-environment jsdom

import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getAdminAccess: vi.fn(),
  redirect: vi.fn(),
  loadDashboard: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    className,
  }: {
    href: string;
    children: ReactNode;
    className?: string;
  }) => (
    <a href={href} className={className}>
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
}));

import { render, screen } from "@/test/react";
import { dashboard, TEST_ADMIN, TEST_EDITOR } from "@/test/admin";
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

describe("admin dashboard page", () => {
  beforeEach(() => {
    mocks.loadDashboard.mockClear();
    mocks.redirect.mockClear();
  });

  it("renders every section for an Admin from one dashboard call", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.loadDashboard.mockResolvedValue({ ok: true, data: dashboard() });

    render(await AdminHomePage());

    expect(mocks.loadDashboard).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("heading", { name: "Content" }),
    ).toBeInTheDocument();
    expect(screen.getByText("FAQs")).toBeInTheDocument();
    expect(
      screen.getByText(
        "4 items · 2 draft · 2 in review · 2 published · 2 unpublished",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Approvals" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Example project")).toBeInTheDocument();
    expect(screen.getByText(/2026-12-10/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Media" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Enquiries" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Awaiting reply")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Staff" })).toBeInTheDocument();
    expect(screen.getByText("Pending invites")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Recent audit activity" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/content\.publish/)).toBeInTheDocument();
  });

  it("hides Admin-only sections when the dashboard returns nulls for an Editor", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));
    mocks.loadDashboard.mockResolvedValue({
      ok: true,
      data: dashboard({ enquiries: null, staff: null, audit: null }),
    });

    render(await AdminHomePage());

    expect(mocks.loadDashboard).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("heading", { name: "Content" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Approvals" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Media" })).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Enquiries" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Staff" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Recent audit activity" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Awaiting reply")).not.toBeInTheDocument();
    expect(screen.queryByText(/content\.publish/)).not.toBeInTheDocument();
  });
});
