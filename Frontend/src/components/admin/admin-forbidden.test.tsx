// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { AdminForbidden } from "@/components/admin/admin-forbidden";
import { render, screen } from "@/test/react";

describe("admin forbidden screen", () => {
  it("refuses an Editor on the enquiries screen and points to the API check", () => {
    render(<AdminForbidden section="enquiries" />);

    expect(
      screen.getByRole("heading", { name: "You do not have access" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Enquiries are personal data and the contract is Admin-only/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Every request is checked again by the API/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/admin",
    );
    expect(screen.queryByRole("form")).toBeNull();
  });

  it("uses the section-specific refusal for approvals", () => {
    render(<AdminForbidden section="approvals" />);

    expect(
      screen.getByText(/Approvals are Admin-only/),
    ).toBeInTheDocument();
  });
});
