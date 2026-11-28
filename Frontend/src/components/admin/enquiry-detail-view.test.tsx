// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { EnquiryDetailView } from "@/components/admin/enquiry-detail-view";
import { enquiryDetail } from "@/test/admin";
import { render, screen } from "@/test/react";

const action = async () => ({ status: "idle" as const });

function renderDetail(
  overrides: Partial<Parameters<typeof EnquiryDetailView>[0]> = {},
) {
  return render(
    <EnquiryDetailView
      enquiry={enquiryDetail({
        status: "In progress",
        first_replied_at: "2026-11-29T10:30:00Z",
        notes: [
          {
            id: "d1234567-89ab-7cde-8f01-23456789abcd",
            body: "Called the client.",
            author: { id: "b1234567-89ab-7cde-8f01-23456789abcd", name: "Sam Staff" },
            created_at: "2026-11-29T10:00:00Z",
          },
        ],
      })}
      updateAction={action}
      noteAction={action}
      deleteAction={action}
      {...overrides}
    />,
  );
}

describe("enquiry detail view", () => {
  it("renders the personal data, notes and London first-reply value", () => {
    renderDetail();

    expect(
      screen.getByRole("heading", { name: "Sam Example" }),
    ).toBeInTheDocument();
    expect(screen.getByText("sam@example.org")).toBeInTheDocument();
    expect(
      screen.getByText("We would like a quote for a new site."),
    ).toBeInTheDocument();
    expect(screen.getByText("Called the client.")).toBeInTheDocument();
    expect(screen.getByText(/Sam Staff/)).toBeInTheDocument();
    expect(screen.getByLabelText("Status")).toHaveValue("In progress");
    expect(screen.getByLabelText(/First replied/)).toHaveValue(
      "2026-11-29T10:30",
    );
  });

  it("offers status, note and confirmed hard-delete forms", () => {
    renderDetail();

    expect(screen.getByRole("button", { name: "Save enquiry" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add note" })).toBeInTheDocument();
    expect(screen.getByLabelText("Note")).toBeRequired();
    expect(
      screen.getByRole("checkbox", {
        name: /permanently deleted now/,
      }),
    ).toBeRequired();
    expect(
      screen.getByRole("button", { name: "Hard-delete enquiry" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ends\s+the 24-month retention period/),
    ).toBeInTheDocument();
  });

  it("shows a notice and an empty note state", () => {
    renderDetail({
      enquiry: enquiryDetail({ notes: [], first_replied_at: null }),
      notice: "Enquiry updated.",
    });

    expect(screen.getByText("Enquiry updated.")).toBeInTheDocument();
    expect(screen.getByText("No internal notes yet.")).toBeInTheDocument();
    expect(screen.getByLabelText(/First replied/)).toHaveValue("");
  });
});
