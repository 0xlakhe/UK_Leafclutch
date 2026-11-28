// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { AdminActionFeedback } from "@/components/admin/admin-action-form";
import { render, screen } from "@/test/react";

describe("admin action feedback", () => {
  it("renders server field errors, the code and the request id", () => {
    render(
      <AdminActionFeedback
        state={{
          status: "error",
          issue: {
            kind: "validation",
            code: "validation_error",
            message: "Check the highlighted fields.",
            fields: { "data.title": "Enter a title." },
            requestId: "req-422",
          },
        }}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Check the highlighted fields.",
    );
    expect(screen.getByText("data.title")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a title.");
    expect(screen.getByText("req-422")).toBeInTheDocument();
  });

  it("offers reload for a version conflict", () => {
    render(
      <AdminActionFeedback
        state={{
          status: "error",
          issue: {
            kind: "conflict",
            code: "version_conflict",
            message: "This item changed.",
            currentVersionId: "version-2",
          },
        }}
        reloadHref="/admin/content/services/item?tab=draft"
      />,
    );

    expect(
      screen.getByRole("link", { name: "Reload the current item" }),
    ).toHaveAttribute("href", "/admin/content/services/item?tab=draft");
    expect(screen.getByText(/version-2/)).toBeInTheDocument();
  });
});
