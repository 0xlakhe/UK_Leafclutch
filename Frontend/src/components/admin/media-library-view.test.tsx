// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { MediaLibraryView } from "@/components/admin/media-library-view";
import { mediaItem } from "@/test/admin";
import { render, screen, within } from "@/test/react";

const action = async () => ({ status: "idle" as const });

function renderLibrary(role: "Admin" | "Editor") {
  render(
    <MediaLibraryView
      role={role}
      items={[
        mediaItem(),
        mediaItem({
          id: "51234567-89ab-7cde-8f01-23456789abcd",
          original_filename: "evidence.pdf",
          mime_type: "application/pdf",
          visibility: "private",
          alt_text: null,
          width: null,
          height: null,
        }),
      ]}
      nextCursor="cursor-2"
      query={{ q: "team", visibility: "public" }}
      notice="Media uploaded and recorded."
      presignAction={action}
      completeAction={action}
    />,
  );
}

describe("media library view", () => {
  it("renders filters, visibility state, sizes and pagination", () => {
    renderLibrary("Editor");

    expect(screen.getByLabelText("Search")).toHaveValue("team");
    expect(screen.getByLabelText("Upload visibility")).toHaveValue("public");
    expect(screen.getByLabelText("Visibility")).toHaveValue("public");
    expect(screen.getByText("Media uploaded and recorded.")).toBeInTheDocument();
    expect(screen.getByText("team.png")).toBeInTheDocument();
    expect(screen.getByText("evidence.pdf")).toBeInTheDocument();
    const table = within(screen.getByRole("table"));
    expect(table.getAllByText("Public").length).toBeGreaterThan(0);
    expect(table.getByText("Private")).toBeInTheDocument();
    expect(screen.getAllByText("2 KB")).toHaveLength(2);
    expect(screen.getByText("1200 × 800")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      "/admin/media?q=team&visibility=public&cursor=cursor-2",
    );
  });

  it("tells an Editor they can upload, edit and delete their own unreferenced uploads", () => {
    renderLibrary("Editor");

    expect(
      screen.getByRole("heading", { name: "Upload media" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Upload, edit, delete own")).toBeInTheDocument();
    expect(
      screen.getByText(/delete their own unreferenced uploads/),
    ).toBeInTheDocument();
    expect(screen.getByText(/403 forbidden/)).toBeInTheDocument();
    expect(screen.getByText(/media_in_use/)).toBeInTheDocument();
    expect(screen.queryByText(/Admin-only/)).toBeNull();
    expect(screen.queryByText(/requires an Admin/)).toBeNull();
  });

  it("tells an Admin that deletion is available for any unreferenced upload and guarded", () => {
    renderLibrary("Admin");

    expect(screen.getByText("Delete any upload")).toBeInTheDocument();
    expect(
      screen.getByText(/Admins can delete any live unreferenced upload/),
    ).toBeInTheDocument();
    expect(screen.getByText(/409 media_in_use|media_in_use/)).toBeInTheDocument();
  });

  it("shows an empty state that still offers the upload flow", () => {
    render(
      <MediaLibraryView
        role="Editor"
        items={[]}
        nextCursor={null}
        query={{}}
        presignAction={action}
        completeAction={action}
      />,
    );

    expect(
      screen.getByText(/No media matches these filters/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Upload media" }),
    ).toBeInTheDocument();
    expect(screen.getByText("End of list")).toBeInTheDocument();
  });
});
