// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { ApprovalsView } from "@/components/admin/approvals-view";
import type { AdminFormAction } from "@/lib/admin/action-state";
import { MEDIA_ID, VERSION_ID, approval } from "@/test/admin";
import { render, screen, within } from "@/test/react";

const action: AdminFormAction = async () => ({ status: "idle" });
const revoke = async () => ({ status: "idle" as const });

const options = {
  projectVersions: [{ id: VERSION_ID, label: "example-project · projects — draft version" }],
  proofItemVersions: [],
  media: [{ id: MEDIA_ID, label: "evidence.pdf · 2048 bytes" }],
  versionsComplete: true,
  mediaComplete: true,
};

describe("approvals view", () => {
  it("renders active, expired and revoked approvals with evidence links", () => {
    render(
      <ApprovalsView
        role="Admin"
        items={[
          approval(),
          approval({
            id: "11234567-89ab-7cde-8f01-23456789abc0",
            active: false,
            revoked_at: null,
            expires_on: "2026-01-01",
          }),
          approval({
            id: "21234567-89ab-7cde-8f01-23456789abc0",
            active: false,
            revoked_at: "2026-11-20T10:00:00Z",
          }),
        ]}
        nextCursor={null}
        query={{}}
        options={options}
        recordAction={action}
        revokeAction={revoke}
      />,
    );

    const table = within(screen.getByRole("table"));
    expect(table.getByText("Active")).toBeInTheDocument();
    expect(table.getByText("Expired")).toBeInTheDocument();
    expect(table.getByText("Revoked")).toBeInTheDocument();
    expect(screen.getByText(/Record a new approval to publish/)).toBeInTheDocument();
    expect(
      screen.getAllByRole("link", { name: "Private evidence" })[0],
    ).toHaveAttribute("href", `/admin/media/${MEDIA_ID}`);
    expect(screen.getAllByRole("button", { name: "Revoke" })).toHaveLength(1);
    expect(screen.getByLabelText("Private evidence")).toHaveValue("");
    expect(
      screen.getByRole("option", { name: "evidence.pdf · 2048 bytes" }),
    ).toBeInTheDocument();
  });

  it("keeps recorded filters and pagination", () => {
    render(
      <ApprovalsView
        role="Admin"
        items={[approval()]}
        nextCursor="cursor-2"
        query={{ status: "active", projectVersionId: VERSION_ID }}
        options={options}
        recordAction={action}
        revokeAction={revoke}
      />,
    );

    expect(screen.getByLabelText("State")).toHaveValue("active");
    expect(screen.getByLabelText("Project version id")).toHaveValue(VERSION_ID);
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      `/admin/approvals?status=active&project_version_id=${VERSION_ID}&cursor=cursor-2`,
    );
  });

  it("shows the evidence dependency instead of a failing record form", () => {
    render(
      <ApprovalsView
        role="Admin"
        items={[]}
        nextCursor={null}
        query={{}}
        options={{ ...options, media: [], mediaComplete: true }}
        recordAction={action}
        revokeAction={revoke}
      />,
    );

    expect(screen.getByText(/No private evidence is available/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Client representative")).toBeNull();
    expect(screen.getByText(/No approvals match these filters/)).toBeInTheDocument();
  });

  it("never offers revoke to an Editor", () => {
    render(
      <ApprovalsView
        role="Editor"
        items={[approval()]}
        nextCursor={null}
        query={{}}
        options={options}
        recordAction={action}
        revokeAction={revoke}
      />,
    );

    expect(screen.queryByRole("button", { name: "Revoke" })).toBeNull();
    expect(screen.getByText("Admin required")).toBeInTheDocument();
  });
});
