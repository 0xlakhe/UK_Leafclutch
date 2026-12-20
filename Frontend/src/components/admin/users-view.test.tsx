// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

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

import { UsersView } from "@/components/admin/users-view";
import { STAFF_ID, adminInvite, staffUser } from "@/test/admin";
import { render, screen, within } from "@/test/react";

const action = async () => ({ status: "idle" as const });

function renderUsers(
  overrides: Partial<Parameters<typeof UsersView>[0]> = {},
) {
  return render(
    <UsersView
      staff={[
        staffUser(),
        staffUser({
          id: "c1234567-89ab-7cde-8f01-23456789abcd",
          name: "Alex Admin",
          email: "alex.admin@example.org",
          role: "Admin",
          disabled_at: "2026-11-20T10:00:00Z",
        }),
      ]}
      staffCursor="staff-cursor"
      staffQuery={{}}
      invites={[adminInvite()]}
      inviteCursor={null}
      inviteQuery={{ status: "pending" }}
      notice="Invite created and queued for delivery."
      createInviteAction={action}
      updateRoleAction={action}
      updateNameAction={action}
      setDisabledAction={action}
      passwordResetAction={action}
      mfaResetAction={action}
      resendInviteAction={action}
      revokeInviteAction={action}
      {...overrides}
    />,
  );
}

describe("users view", () => {
  it("renders staff accounts with role, state, MFA and account actions", () => {
    renderUsers();

    const staffTable = within(
      screen.getByRole("region", { name: "Staff accounts" }),
    );
    expect(staffTable.getByText("Sam Staff")).toBeInTheDocument();
    expect(staffTable.getByText("sam.staff@example.org")).toBeInTheDocument();
    expect(staffTable.getByText("Alex Admin")).toBeInTheDocument();
    expect(staffTable.getByText("Disabled 20 Nov 2026")).toBeInTheDocument();
    expect(staffTable.getByText("Active")).toBeInTheDocument();
    expect(staffTable.getAllByText("Enrolled")).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Change role" })).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Change name" })).toHaveLength(2);
    expect(screen.getAllByLabelText("Display name")).toHaveLength(2);
    expect(screen.getAllByLabelText("Display name")[0]).toHaveValue("Sam Staff");
    expect(screen.getAllByLabelText("Display name")[0]).toHaveAttribute(
      "maxlength",
      "200",
    );
    expect(
      screen.getAllByRole("button", { name: "Send password reset" }),
    ).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Reset MFA" })).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Disable" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enable" })).toBeInTheDocument();
    expect(screen.getAllByLabelText("Role")[0]).toHaveValue("Editor");
    expect(screen.getByText("Invite created and queued for delivery.")).toBeInTheDocument();
    expect(screen.getByText(/409 last_admin/)).toBeInTheDocument();
  });

  it("renders invite creation, status tabs and pending actions", () => {
    renderUsers();

    expect(screen.getByLabelText("Name")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Invite role")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Create invite" }),
    ).toBeInTheDocument();

    const tabs = screen.getByRole("navigation", { name: "Invite status" });
    expect(within(tabs).getByRole("link", { name: "Pending" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(tabs).getByRole("link", { name: "Accepted" })).toHaveAttribute(
      "href",
      "/admin/users?invite_status=accepted",
    );

    expect(screen.getByText("new.staff@example.org")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resend" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Revoke" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      "/admin/users?cursor=staff-cursor",
    );
  });

  it("offers no action for an accepted invite and explains an empty list", () => {
    renderUsers({ invites: [], inviteQuery: { status: "accepted" } });

    expect(
      screen.getByText(/No accepted invites/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resend" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Revoke" })).toBeNull();
  });

  it("keeps the invite search and filter state", () => {
    renderUsers({ inviteQuery: { status: "expired", q: "kim" } });

    expect(screen.getByLabelText("Search invites")).toHaveValue("kim");
    expect(
      screen.getByRole("link", { name: "Expired" }),
    ).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: "Resend" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke" })).toBeNull();
  });

  it("shows the staff id for support without a delete control", () => {
    renderUsers();

    expect(screen.getByText(STAFF_ID)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  });
});
