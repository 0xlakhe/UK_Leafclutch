// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { AuditView } from "@/components/admin/audit-view";
import { ENQUIRY_ID, auditEntry } from "@/test/admin";
import { render, screen, within } from "@/test/react";

const ACTOR_ID = "11234567-89ab-7cde-8f01-23456789abcd";

describe("audit view", () => {
  it("renders safe metadata only, filtering sensitive values defensively", () => {
    render(
      <AuditView
        items={[
          auditEntry({
            summary: "Status changed for sam@example.org",
            changes: {
              status: "In progress",
              email: "sam@example.org",
              note_body: "Called about the quote",
              token_hash: "abc123",
              nested: { email: "sam@example.org" },
            },
          }),
        ]}
        nextCursor="cursor-2"
        query={{ actorId: ACTOR_ID, entityType: "enquiry" }}
      />,
    );

    const table = within(screen.getByRole("table"));
    expect(table.getByText("enquiry.status")).toBeInTheDocument();
    expect(table.getByText(ENQUIRY_ID)).toBeInTheDocument();
    expect(table.getByText("Other Admin")).toBeInTheDocument();
    expect(table.getByText("Status changed for [Filtered]")).toBeInTheDocument();
    expect(table.getByText("5 fields")).toBeInTheDocument();

    expect(screen.getByText("In progress")).toBeInTheDocument();
    expect(screen.getAllByText("[Filtered]").length).toBe(4);
    expect(screen.queryByText(/sam@example.org/)).toBeNull();
    expect(screen.queryByText(/Called about the quote/)).toBeNull();
    expect(screen.queryByText(/abc123/)).toBeNull();
  });

  it("keeps filters and pagination", () => {
    render(
      <AuditView
        items={[auditEntry()]}
        nextCursor="cursor-2"
        query={{
          actorId: ACTOR_ID,
          entityType: "enquiry",
          entityId: ENQUIRY_ID,
          from: "2026-11-01",
          to: "2026-11-30",
        }}
      />,
    );

    expect(screen.getByLabelText("Actor id")).toHaveValue(ACTOR_ID);
    expect(screen.getByLabelText("Entity type")).toHaveValue("enquiry");
    expect(screen.getByLabelText("Entity id")).toHaveValue(ENQUIRY_ID);
    expect(screen.getByLabelText("From")).toHaveValue("2026-11-01");
    expect(screen.getByLabelText("To")).toHaveValue("2026-11-30");
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      `/admin/audit?actor_id=${ACTOR_ID}&entity_type=enquiry&entity_id=${ENQUIRY_ID}&from=2026-11-01&to=2026-11-30&cursor=cursor-2`,
    );
  });

  it("shows an empty state, filter error and explains redaction", () => {
    render(
      <AuditView
        items={[]}
        nextCursor={null}
        query={{}}
        filterError="The start date must not be after the end date."
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "The start date must not be after the end date.",
    );
    expect(
      screen.getByText(/No audit entries match these filters/),
    ).toBeInTheDocument();
    expect(screen.getByText("End of list")).toBeInTheDocument();
    expect(screen.getByText(/IP addresses or user agents/))
      .toBeInTheDocument();
  });

  it("labels a system actor when no staff member is recorded", () => {
    render(
      <AuditView
        items={[
          auditEntry({
            actor: null,
            action: "auth.sign_in_failed",
            changes: {},
          }),
        ]}
        nextCursor={null}
        query={{}}
      />,
    );

    expect(screen.getByText("BFF or system")).toBeInTheDocument();
    expect(screen.getByText("No metadata")).toBeInTheDocument();
  });
});
