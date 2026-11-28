// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { PreviewView } from "@/components/admin/preview-view";
import { itemDetail } from "@/test/admin";
import { render, screen } from "@/test/react";

describe("staff preview", () => {
  it("labels the draft preview and renders the stored payload", () => {
    render(
      <PreviewView
        collection="projects"
        item={itemDetail({
          collection: "projects",
          slug: "example-project",
          published_version_id: null,
          draft: {
            id: "11234567-89ab-7cde-8f01-23456789abcd",
            version_number: 3,
            created_at: "2026-11-28T10:00:00Z",
            created_by: null,
            data: {
              collection: "projects",
              title: "A previewed project",
              client_need: "A need",
              work_done: "The work",
              technologies: ["TypeScript"],
              media: [],
            },
          },
        })}
      />,
    );

    expect(screen.getByText(/Staff preview · not published/)).toBeInTheDocument();
    expect(screen.getByText(/no-store/)).toBeInTheDocument();
    expect(screen.getByText(/noindex/)).toBeInTheDocument();
    expect(screen.getByText("A previewed project")).toBeInTheDocument();
    expect(screen.getByText("TypeScript")).toBeInTheDocument();
    expect(screen.getByText("Unpublished")).toBeInTheDocument();
  });
});
