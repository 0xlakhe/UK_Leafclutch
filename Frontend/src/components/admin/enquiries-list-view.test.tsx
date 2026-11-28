// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { EnquiriesListView } from "@/components/admin/enquiries-list-view";
import { ENQUIRY_ID, enquiryDetail } from "@/test/admin";
import { render, screen, within } from "@/test/react";

describe("enquiries list view", () => {
  it("renders filters, status, first reply and an export link", () => {
    render(
      <EnquiriesListView
        items={[
          enquiryDetail({
            status: "In progress",
            first_replied_at: "2026-11-29T10:30:00Z",
            notes: [],
          }),
        ]}
        nextCursor="cursor-2"
        query={{ status: "In progress", q: "sam", from: "2026-11-01" }}
      />,
    );

    expect(screen.getByLabelText("Status")).toHaveValue("In progress");
    expect(screen.getByLabelText("Search")).toHaveValue("sam");
    expect(screen.getByLabelText("Received from")).toHaveValue("2026-11-01");
    expect(screen.getByText("Sam Example")).toBeInTheDocument();
    expect(screen.getByText("Example Ltd")).toBeInTheDocument();
    expect(
      within(screen.getByRole("table")).getByText("In progress"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Notes" })).toBeNull();
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      "/admin/enquiries/export?status=In+progress&q=sam&from=2026-11-01",
    );
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      "/admin/enquiries?status=In+progress&q=sam&from=2026-11-01&cursor=cursor-2",
    );
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute(
      "href",
      `/admin/enquiries/${ENQUIRY_ID}`,
    );
  });

  it("shows the empty state and the privacy note", () => {
    render(
      <EnquiriesListView items={[]} nextCursor={null} query={{ status: "New" }} />,
    );

    expect(
      screen.getByText(/No enquiries match these filters/),
    ).toBeInTheDocument();
    expect(screen.getByText(/retained for 24 months/)).toBeInTheDocument();
    expect(screen.getByText("End of list")).toBeInTheDocument();
  });

  it("shows an invalid date range instead of a misleading list", () => {
    render(
      <EnquiriesListView
        items={[]}
        nextCursor={null}
        query={{ from: "2026-11-30", to: "2026-11-01" }}
        filterError="The start date must not be after the end date."
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "The start date must not be after the end date.",
    );
    expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
      "href",
      "/admin/enquiries/export?from=2026-11-30&to=2026-11-01",
    );
  });
});
