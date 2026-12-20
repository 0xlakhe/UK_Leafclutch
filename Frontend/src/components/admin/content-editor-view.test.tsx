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
  TEST_EDITOR,
  TEST_OTHER_ADMIN,
  VERSION_ID,
  itemDetail,
  version,
  versionSummary,
} from "@/test/admin";
import { render, screen } from "@/test/react";

const action: AdminFormAction = async () => ({ status: "idle" });

const editorSummary = { id: TEST_EDITOR.id, name: TEST_EDITOR.name };

function renderEditor({
  collection = "services",
  role = "Admin" as const,
  item = itemDetail(),
  tab = "draft" as const,
  versions = [versionSummary()],
  versionDetail = null,
  profileId,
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
      profileId={profileId ?? (role === "Admin" ? TEST_ADMIN.id : TEST_EDITOR.id)}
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

  it("lets an Editor delete their own unreviewed draft", () => {
    renderEditor({
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({ created_by: editorSummary }),
    });

    expect(screen.getByRole("button", { name: "Delete item" })).toBeInTheDocument();
    expect(screen.queryByText(/Soft delete requires an Admin/)).toBeNull();
    expect(
      screen.getByText(/Editors may delete only their own unreviewed draft/),
    ).toBeInTheDocument();
  });

  it("refuses an Editor delete for another owner or a null creator", () => {
    renderEditor({
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({
        created_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name },
      }),
    });

    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(
      screen.getByText(/Only the Editor who created this draft/),
    ).toBeInTheDocument();
  });

  it("explains the null creator refusal to an Editor", () => {
    renderEditor({
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({ created_by: null }),
    });

    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(screen.getByText(/no recorded creator/)).toBeInTheDocument();
    expect(screen.getByText(/Only an Admin can delete it/)).toBeInTheDocument();
  });

  it("refuses an Editor delete while the draft is in review", () => {
    renderEditor({
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({
        created_by: editorSummary,
        draft_state: "in_review",
      }),
    });

    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(screen.getByText(/This draft is in review/)).toBeInTheDocument();
  });

  it("refuses an Editor delete while the item is published", () => {
    renderEditor({
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({
        created_by: editorSummary,
        published_version_id: VERSION_ID,
      }),
    });

    expect(screen.queryByRole("button", { name: "Delete item" })).toBeNull();
    expect(
      screen.getByText(/Unpublish this item before deleting it/),
    ).toBeInTheDocument();
  });

  it("explains the fixed collection delete refusal to an Editor", () => {
    renderEditor({
      collection: "page-sections",
      role: "Editor",
      profileId: TEST_EDITOR.id,
      item: itemDetail({
        collection: "page-sections",
        key: "hero",
        slug: null,
        created_by: editorSummary,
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
  });

  it("lets an Admin delete an in-review item created by an Editor", () => {
    renderEditor({
      role: "Admin",
      profileId: TEST_ADMIN.id,
      item: itemDetail({
        created_by: editorSummary,
        draft_state: "in_review",
      }),
    });

    expect(screen.getByRole("button", { name: "Delete item" })).toBeInTheDocument();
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

  it("offers a starter hero payload when a seeded section has no draft or published version", () => {
    renderEditor({
      collection: "page-sections",
      role: "Admin",
      item: itemDetail({
        collection: "page-sections",
        key: "hero",
        slug: null,
        draft: null,
        published: null,
        draft_version_id: null,
        published_version_id: null,
      }),
      versions: [],
    });

    expect(
      screen.getByRole("heading", { name: "Create first draft" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Create first draft" }),
    ).toBeInTheDocument();

    const textarea = screen.getByLabelText("JSON payload") as HTMLTextAreaElement;
    expect(JSON.parse(textarea.value)).toEqual({
      collection: "page-sections",
      payload: {
        section_key: "hero",
        headline: "",
        introduction: null,
        primary_action: { label: "Enquire", href: "/#contact" },
        secondary_action: { label: "See work", href: "/#work" },
        media_id: null,
      },
    });
    expect(screen.queryByText(/There is no current draft/)).toBeNull();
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

  it("offers the site-settings singleton starter payload as a first draft", () => {
    renderEditor({
      collection: "site-settings",
      role: "Editor",
      item: itemDetail({
        collection: "site-settings",
        key: "site",
        slug: null,
        draft: null,
        published: null,
        draft_version_id: null,
        published_version_id: null,
      }),
      versions: [],
    });

    expect(
      screen.getByRole("heading", { name: "Create first draft" }),
    ).toBeInTheDocument();

    const textarea = screen.getByLabelText("JSON payload") as HTMLTextAreaElement;
    expect(JSON.parse(textarea.value)).toEqual({
      collection: "site-settings",
      legal_name: "",
      country_of_incorporation: "",
      geographic_address: "",
      contact_email: "",
      phone: null,
      home_registry: null,
      registration_number: null,
      head_office_location: null,
      legal_form: null,
      limited_liability_status: null,
      insolvency_information: null,
      vat_number: null,
      working_hours: [],
      footer_links: [],
      seo_defaults: {
        meta_title: null,
        meta_description: null,
        default_social_image_media_id: null,
      },
    });

    const form = textarea.closest("form");
    expect(form?.querySelector('input[name="identity_key"]')).toHaveValue("site");
    expect(
      form?.querySelector('input[name="expected_version_id"]'),
    ).toBeNull();
    expect(
      screen.getByText(/Site settings is the singleton/),
    ).toBeInTheDocument();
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

  it("shows version 1 as the draft with history and lifecycle actions after a first save", () => {
    renderEditor({
      collection: "page-sections",
      role: "Admin",
      item: itemDetail({
        collection: "page-sections",
        key: "hero",
        slug: null,
        draft: version({
          id: VERSION_ID,
          version_number: 1,
          data: {
            collection: "page-sections",
            payload: { section_key: "hero", headline: "" },
          },
        }),
        published: null,
        draft_version_id: VERSION_ID,
        published_version_id: null,
      }),
      versions: [versionSummary({ id: VERSION_ID, version_number: 1 })],
    });

    expect(
      screen.getByRole("heading", { name: "Draft payload" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Draft 1, created/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Submit for review" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Publish draft" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "1" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Create first draft" }),
    ).toBeNull();
  });

  it("keeps the unpublish explanation when a published item has no draft", () => {
    renderEditor({
      collection: "page-sections",
      role: "Admin",
      item: itemDetail({
        collection: "page-sections",
        key: "hero",
        slug: null,
        draft: null,
        published: version({
          version_number: 2,
          data: {
            collection: "page-sections",
            payload: { section_key: "hero", headline: "Live" },
          },
        }),
        draft_version_id: null,
        published_version_id: VERSION_ID,
      }),
    });

    expect(screen.getByText(/There is no current draft/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Create first draft" }),
    ).toBeNull();
    expect(screen.queryByLabelText("JSON payload")).toBeNull();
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
