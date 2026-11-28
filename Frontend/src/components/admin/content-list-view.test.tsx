// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { ContentListView } from "@/components/admin/content-list-view";
import type { AdminFormAction } from "@/lib/admin/action-state";
import {
  CATEGORY_ID,
  ITEM_ID,
  VERSION_ID,
  itemSummary,
} from "@/test/admin";
import { render, screen } from "@/test/react";

const action: AdminFormAction = async () => ({ status: "idle" });

function publishedItem() {
  return itemSummary({
    published_version_id: VERSION_ID,
    draft_state: "in_review",
    updated_at: "2026-11-28T10:00:00Z",
    updated_by: { id: "user", name: "Alex Admin" },
  });
}

describe("content list view", () => {
  it("renders filters, status indicators and filtered pagination", () => {
    render(
      <ContentListView
        collection="services"
        role="Admin"
        items={[publishedItem()]}
        nextCursor="cursor-2"
        query={{ status: "draft", q: "example" }}
        categoryOptions={[{ id: CATEGORY_ID, label: "design" }]}
        createAction={action}
        reorderAction={action}
      />,
    );

    expect(screen.getByLabelText("Status")).toHaveValue("draft");
    expect(screen.getByLabelText("Search")).toHaveValue("example");
    expect(screen.getAllByLabelText("Service category")).toHaveLength(2);
    expect(screen.getByText("example-service")).toBeInTheDocument();
    expect(screen.getAllByText("In review").length).toBeGreaterThan(0);
    expect(screen.getByText("Published")).toBeInTheDocument();
    expect(screen.getByText("Alex Admin")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      "/admin/content/services?status=draft&q=example&cursor=cursor-2",
    );
  });

  it("shows create but hides order for an Editor", () => {
    render(
      <ContentListView
        collection="services"
        role="Editor"
        items={[itemSummary()]}
        nextCursor={null}
        query={{}}
        orderItems={[{ id: ITEM_ID, label: "example-service" }]}
        createAction={action}
        reorderAction={action}
      />,
    );

    expect(screen.getByText("Create services item")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Published order" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Publish order" })).toBeNull();
    expect(
      screen.getByText(/Publishing, unpublishing/),
    ).toBeInTheDocument();
  });

  it("shows create and order to an Admin", () => {
    render(
      <ContentListView
        collection="services"
        role="Admin"
        items={[itemSummary()]}
        nextCursor={null}
        query={{}}
        orderItems={[{ id: ITEM_ID, label: "example-service" }]}
        createAction={action}
        reorderAction={action}
      />,
    );

    expect(screen.getByText("Create services item")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Published order" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Publish order" }),
    ).toBeInTheDocument();
  });

  it("explains fixed collection refusals without create or order controls", () => {
    render(
      <ContentListView
        collection="page-sections"
        role="Admin"
        items={[itemSummary({ collection: "page-sections", key: "hero", slug: null })]}
        nextCursor={null}
        query={{}}
        createAction={action}
        reorderAction={action}
      />,
    );

    expect(
      screen.getByText(/Fixed records are seeded/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Create page sections item/)).toBeNull();
    expect(screen.queryByRole("heading", { name: "Published order" })).toBeNull();
    expect(screen.getByText("hero")).toBeInTheDocument();
  });
});
