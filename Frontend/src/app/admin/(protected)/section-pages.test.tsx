// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getAdminAccess: vi.fn(),
  redirect: vi.fn(),
  loadMediaList: vi.fn(),
  loadEnquiryList: vi.fn(),
  loadApprovalList: vi.fn(),
  loadApprovalOptions: vi.fn(),
  loadStaffList: vi.fn(),
  loadInviteList: vi.fn(),
  loadAuditList: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("next/navigation", () => ({
  redirect: mocks.redirect,
}));

vi.mock("@/lib/admin/access", () => ({
  getAdminAccess: mocks.getAdminAccess,
}));

vi.mock("@/lib/admin/service-data", () => ({
  loadMediaList: mocks.loadMediaList,
  loadEnquiryList: mocks.loadEnquiryList,
  loadApprovalList: mocks.loadApprovalList,
  loadApprovalOptions: mocks.loadApprovalOptions,
  loadStaffList: mocks.loadStaffList,
  loadInviteList: mocks.loadInviteList,
  loadAuditList: mocks.loadAuditList,
}));

import { waitFor } from "@testing-library/react";

import { render, screen } from "@/test/react";
import { TEST_ADMIN, TEST_EDITOR } from "@/test/admin";
import ApprovalsPage from "./approvals/page";
import AuditPage from "./audit/page";
import EnquiriesPage from "./enquiries/page";
import MediaPage from "./media/page";
import UsersPage from "./users/page";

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

const noParams = { searchParams: Promise.resolve({}) };
const emptyList = { ok: true, data: { items: [], next_cursor: null } };

describe("Admin-only section pages", () => {
  it.each([
    ["approvals", ApprovalsPage, /Approvals are Admin-only/],
    ["enquiries", EnquiriesPage, /Enquiries are personal data/],
    ["users", UsersPage, /Staff accounts and invites are Admin-only/],
    ["audit", AuditPage, /The audit log is Admin-only/],
  ])("rejects an Editor on a direct %s visit", async (_section, Page, refusal) => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));

    render(await Page(noParams));

    expect(
      screen.getByRole("heading", { name: "You do not have access" }),
    ).toBeInTheDocument();
    expect(screen.getByText(refusal)).toBeInTheDocument();
  });

  it("does not call the list services for a refused Editor", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));
    mocks.loadEnquiryList.mockClear();
    mocks.loadApprovalList.mockClear();
    mocks.loadStaffList.mockClear();
    mocks.loadAuditList.mockClear();

    await EnquiriesPage(noParams);
    await ApprovalsPage(noParams);
    await UsersPage(noParams);
    await AuditPage(noParams);

    expect(mocks.loadEnquiryList).not.toHaveBeenCalled();
    expect(mocks.loadApprovalList).not.toHaveBeenCalled();
    expect(mocks.loadStaffList).not.toHaveBeenCalled();
    expect(mocks.loadAuditList).not.toHaveBeenCalled();
  });

  it("lets an Editor open the media library", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Editor"));
    mocks.loadMediaList.mockResolvedValue(emptyList);

    render(await MediaPage(noParams));

    expect(
      screen.getByRole("heading", { name: "Media library" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Upload media" }),
    ).toBeInTheDocument();
    expect(mocks.redirect).not.toHaveBeenCalled();
  });

  it("renders an Admin-only screen for an Admin", async () => {
    mocks.getAdminAccess.mockResolvedValue(access("Admin"));
    mocks.loadAuditList.mockResolvedValue(emptyList);

    render(await AuditPage(noParams));

    expect(
      screen.getByRole("heading", { name: "Audit log" }),
    ).toBeInTheDocument();
    await waitFor(() => expect(mocks.loadAuditList).toHaveBeenCalled());
  });
});
