// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  usePathname: () => "/admin/content/services",
}));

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

import { AdminNav } from "@/components/admin/admin-nav";
import { render, screen } from "@/test/react";

describe("admin navigation", () => {
  it("shows every section to an Admin and marks the active one", () => {
    render(<AdminNav role="Admin" />);

    for (const label of [
      "Today",
      "Content",
      "Media",
      "Approvals",
      "Enquiries",
      "Users",
      "Audit",
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }

    expect(screen.getByRole("link", { name: /Content/ })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("hides Admin-only screens from an Editor", () => {
    render(<AdminNav role="Editor" />);

    expect(screen.getByText("Today")).toBeInTheDocument();
    expect(screen.getByText("Content")).toBeInTheDocument();
    expect(screen.getByText("Media")).toBeInTheDocument();
    expect(screen.queryByText("Approvals")).toBeNull();
    expect(screen.queryByText("Enquiries")).toBeNull();
    expect(screen.queryByText("Users")).toBeNull();
    expect(screen.queryByText("Audit")).toBeNull();
  });
});
