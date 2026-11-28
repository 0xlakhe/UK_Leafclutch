// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { MediaDetailView } from "@/components/admin/media-detail-view";
import { mediaItem } from "@/test/admin";
import { render, screen } from "@/test/react";

const action = async () => ({ status: "idle" as const });

function renderDetail(
  overrides: Partial<Parameters<typeof MediaDetailView>[0]> = {},
) {
  return render(
    <MediaDetailView
      media={mediaItem()}
      role="Admin"
      previewUrl="https://storage.example.org/public/team.png"
      previewExpiresAt={null}
      previewError={null}
      updateAction={action}
      deleteAction={action}
      {...overrides}
    />,
  );
}

describe("media detail view", () => {
  it("previews a public image with its alt text and editable metadata", () => {
    renderDetail();

    expect(screen.getByRole("img", { name: "Team at a desk" })).toHaveAttribute(
      "src",
      "https://storage.example.org/public/team.png",
    );
    expect(screen.getByLabelText("Alt text")).toHaveValue("Team at a desk");
    expect(screen.getByLabelText("File name")).toHaveValue("team.png");
    expect(screen.getByLabelText("Visibility")).toHaveValue("public");
    expect(screen.getByLabelText("Width (px)")).toHaveValue(1200);
    expect(
      screen.getByRole("button", { name: "Save metadata" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Delete media" }),
    ).toBeInTheDocument();
  });

  it("shows a signed private preview and expiry for PDF evidence", () => {
    renderDetail({
      media: mediaItem({
        visibility: "private",
        mime_type: "application/pdf",
        original_filename: "evidence.pdf",
        width: null,
        height: null,
        alt_text: null,
      }),
      previewUrl: "https://storage.example.org/signed/evidence.pdf",
      previewExpiresAt: "2026-11-29T12:05:00Z",
    });

    expect(screen.getByText(/expires after five minutes/)).toBeInTheDocument();
    expect(screen.getByText(/this link expires 29 Nov 2026/)).toBeInTheDocument();
    expect(screen.queryByRole("img")).toBeNull();
    expect(
      screen.getByRole("link", {
        name: "Open private evidence in a new tab",
      }),
    ).toHaveAttribute(
      "href",
      "https://storage.example.org/signed/evidence.pdf",
    );
  });

  it("shows a preview failure without hiding the rest of the screen", () => {
    renderDetail({
      previewUrl: null,
      previewError: "The API is temporarily unavailable. (request id abc123)",
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "The API is temporarily unavailable.",
    );
    expect(
      screen.getByRole("button", { name: "Save metadata" }),
    ).toBeInTheDocument();
  });

  it("refuses delete to an Editor and explains the media_in_use guard", () => {
    renderDetail({ role: "Editor" });

    expect(screen.queryByRole("button", { name: "Delete media" })).toBeNull();
    expect(
      screen.getByText(/Deleting media requires an Admin/),
    ).toBeInTheDocument();
  });

  it("marks a soft-deleted record and hides its edit form", () => {
    renderDetail({
      media: mediaItem({ deleted_at: "2026-11-29T10:00:00Z" }),
    });

    expect(screen.getByText("Soft-deleted")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save metadata" })).toBeNull();
  });
});
