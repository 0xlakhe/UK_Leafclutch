// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { ContentEditorView } from "@/components/admin/content-editor-view";
import type { AdminFormAction } from "@/lib/admin/action-state";
import type { Collection, ContentItemDetail } from "@/lib/admin/collections";
import {
  OLD_VERSION_ID,
  TEST_ADMIN,
  TEST_OTHER_ADMIN,
  VERSION_ID,
  itemDetail,
  version,
  versionSummary,
} from "@/test/admin";
import { render, screen } from "@/test/react";

const action: AdminFormAction = async () => ({ status: "idle" });

function renderEditor({
  collection = "services",
  role = "Admin" as const,
  item = itemDetail(),
  tab = "draft" as const,
  versions = [versionSummary()],
  versionDetail = null,
  profileId = TEST_ADMIN.id,
}: {
  collection?: Collection;
  role?: "Admin" | "Editor";
  item?: ContentItemDetail;
  tab?: "draft" | "published";
  versions?: ReturnType<typeof versionSummary>[];
  versionDetail?: ReturnType<typeof version> | null;
  profileId?: string;
}) {
  render(
    <ContentEditorView
      collection={collection}
      role={role}
      profileId={profileId}
      item={item}
      versions={versions}
      versionDetail={versionDetail}
      tab={tab}
      saveAction={action}
      submitAction={action}
      publishAction={action}
      unpublishAction={action}
      rollbackAction={action}
      deleteAction={action}
      approveLegalAction={action}
      approveProductAction={action}
    />,
  );
}

describe("content editor view", () => {
  it("shows save and submit to an Editor but hides Admin actions", () => {
    renderEditor({ role: "Editor" });

    expect(screen.getByRole("button", { name: "Save draft" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Submit for review" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Publish draft" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Rollback" })).toBeNull();
    expect(screen.getByText(/Publishing, unpublishing, rollback/)).toBeInTheDocument();
  });

  it("shows publish, delete and rollback to an Admin", () => {
    renderEditor({
      role: "Admin",
      versions: [
        versionSummary(),
        versionSummary({ id: OLD_VERSION_ID, version_number: 2 }),
      ],
    });

    expect(
      screen.getByRole("button", { name: "Publish draft" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete item" })).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: "Rollback" }).length,
    ).toBeGreaterThan(0);
  });

  it("explains a fixed collection delete refusal without a delete form", () => {
    renderEditor({
      collection: "page-sections",
      role: "Admin",
      item: itemDetail({
        collection: "page-sections",
        key: "hero",
        slug: null,
        draft: version({
          data: {
            collection: "page-sections",
            payload: { section_key: "hero", headline: "Hello" },
          },
        }),
      }),
    });

    expect(
      screen.getByText(/Page sections cannot be deleted/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(screen.getByText(/Fixed records are seeded/)).toBeInTheDocument();
  });

  it("lets an Editor draft the site-settings singleton and explains its refusals", () => {
    renderEditor({
      collection: "site-settings",
      role: "Editor",
      item: itemDetail({
        collection: "site-settings",
        key: "site",
        slug: null,
        draft: version({
          data: {
            collection: "site-settings",
            legal_name: "Example Ltd",
            country_of_incorporation: "United Kingdom",
            geographic_address: "London",
            contact_email: "hello@example.org",
            working_hours: [],
            footer_links: [],
            seo_defaults: {},
          },
        }),
      }),
    });

    expect(screen.getByLabelText("JSON payload")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Save draft" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Site settings is the singleton/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
  });

  it("blocks legal approval for the draft author and allows another Admin", () => {
    const legalItem = itemDetail({
      collection: "legal-pages",
      key: "privacy",
      slug: null,
      draft: version({
        data: {
          collection: "legal-pages",
          title: "Privacy",
          body: "Body",
          effective_on: "2026-11-01",
        },
        created_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name },
      }),
    });

    renderEditor({
      collection: "legal-pages",
      role: "Admin",
      item: legalItem,
      profileId: TEST_ADMIN.id,
    });

    expect(
      screen.getByText(/You authored the current draft/),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Approve legal version" }),
    ).toBeNull();
  });

  it("shows legal approval to an Admin who did not author the draft", () => {
    renderEditor({
      collection: "legal-pages",
      role: "Admin",
      profileId: TEST_OTHER_ADMIN.id,
      item: itemDetail({
        collection: "legal-pages",
        key: "privacy",
        slug: null,
        draft: version({
          data: {
            collection: "legal-pages",
            title: "Privacy",
            body: "Body",
            effective_on: "2026-11-01",
          },
        }),
      }),
    });

    expect(
      screen.getByRole("button", { name: "Approve legal version" }),
    ).toBeInTheDocument();
  });

  it("shows the client approval gate without inventing approval", () => {
    renderEditor({
      collection: "projects",
      role: "Admin",
      item: itemDetail({
        collection: "projects",
        slug: "example-project",
        approval: null,
        draft: version({
          data: {
            collection: "projects",
            title: "Example",
            client_need: "Need",
            work_done: "Work",
            technologies: [],
            media: [],
          },
        }),
      }),
    });

    expect(
      screen.getByText(/No active client approval is recorded/),
    ).toBeInTheDocument();
    expect(screen.getByText(/does not fake an approval/)).toBeInTheDocument();
  });

  it("renders the active client approval summary", () => {
    renderEditor({
      collection: "projects",
      role: "Admin",
      item: itemDetail({
        collection: "projects",
        slug: "example-project",
        approval: {
          id: VERSION_ID,
          approved_by: "Client",
          approved_on: "2026-11-01",
          expires_on: "2027-11-01",
          revoked_at: null,
          active: true,
        },
      }),
    });

    expect(screen.getByText(/Active client approval by/)).toBeInTheDocument();
    expect(screen.getByText(/Client/)).toBeInTheDocument();
  });

  it("shows UK product approval only to an Admin", () => {
    const product = itemDetail({
      collection: "products",
      slug: "example-product",
      draft: version({
        data: {
          collection: "products",
          name: "Example",
          summary: "Summary",
        },
      }),
    });

    renderEditor({ collection: "products", role: "Admin", item: product });
    expect(
      screen.getByRole("button", { name: "Approve for UK" }),
    ).toBeInTheDocument();
  });

  it("renders the published tab and its unpublish action", () => {
    renderEditor({
      role: "Admin",
      tab: "published",
      item: itemDetail({
        published_version_id: VERSION_ID,
        published: version({ version_number: 2 }),
      }),
    });

    expect(
      screen.getByRole("heading", { name: "Published version" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Version 2/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Unpublish" }),
    ).toBeInTheDocument();
  });

  it("shows version history and a selected version payload", () => {
    renderEditor({
      role: "Editor",
      versions: [
        versionSummary(),
        versionSummary({ id: OLD_VERSION_ID, version_number: 2 }),
      ],
      versionDetail: version({ id: OLD_VERSION_ID, version_number: 2 }),
    });

    expect(
      screen.getByRole("heading", { name: "Version history" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Version 2 payload/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "View" })).toHaveLength(2);
  });
});
