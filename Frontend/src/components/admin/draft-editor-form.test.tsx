// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { waitFor } from "@testing-library/react";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { DraftEditorForm } from "@/components/admin/draft-editor-form";
import type {
  AdminActionState,
  AdminFormAction,
} from "@/lib/admin/action-state";
import type { Collection } from "@/lib/admin/collections";
import { CATEGORY_ID, VERSION_ID } from "@/test/admin";
import { fireEvent, render, screen } from "@/test/react";

const payload = {
  collection: "services",
  category_id: CATEGORY_ID,
  title: "Example service",
  short_description: "A short description.",
};

const heroPayload = {
  collection: "page-sections",
  payload: {
    section_key: "hero",
    headline: "",
    introduction: null,
    primary_action: { label: "Enquire", href: "/#contact" },
    secondary_action: { label: "See work", href: "/#work" },
    media_id: null,
  },
};

function renderEditor(
  overrides: {
    collection?: Collection;
    identityKey?: string | null;
    initialText?: string;
    expectedVersionId?: string | null;
    action?: (
      state: AdminActionState,
      formData: FormData,
    ) => Promise<AdminActionState>;
    canEdit?: boolean;
  } = {},
) {
  const action = vi.fn<AdminFormAction>(
    overrides.action ??
      (async () => ({
        status: "success",
        message: "Saved as version 4.",
      })),
  );

  render(
    <DraftEditorForm
      collection={overrides.collection ?? "services"}
      identityKey={overrides.identityKey ?? null}
      identityKind={null}
      initialText={overrides.initialText ?? JSON.stringify(payload)}
      expectedVersionId={
        overrides.expectedVersionId === undefined
          ? VERSION_ID
          : overrides.expectedVersionId
      }
      canEdit={overrides.canEdit ?? true}
      categoryOptions={[{ id: CATEGORY_ID, label: "design" }]}
      action={action}
      reloadHref={`/admin/content/services/item?tab=draft`}
    />,
  );

  return { action };
}

describe("draft JSON editor", () => {
  it("blocks submit and announces invalid JSON without calling the action", () => {
    const { action } = renderEditor();
    const textarea = screen.getByLabelText("JSON payload");
    fireEvent.change(textarea, { target: { value: "{ broken" } });
    fireEvent.submit(
      screen.getByRole("button", { name: "Save draft" }).closest("form")!,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("not valid JSON");
    expect(action).not.toHaveBeenCalled();
  });

  it("formats valid JSON locally", () => {
    renderEditor({ initialText: JSON.stringify(payload) });
    fireEvent.click(screen.getByRole("button", { name: "Format JSON" }));

    expect(screen.getByLabelText("JSON payload")).toHaveValue(
      JSON.stringify(payload, null, 2),
    );
    expect(screen.getByText(/JSON formatted/)).toBeInTheDocument();
  });

  it("submits the payload with the expected version id", async () => {
    const action = vi.fn<AdminFormAction>(async () => ({
      status: "success",
      message: "Saved as version 4.",
    }));
    renderEditor({ action });
    fireEvent.submit(
      screen.getByRole("button", { name: "Save draft" }).closest("form")!,
    );

    await waitFor(() => expect(action).toHaveBeenCalled());
    const formData = action.mock.calls[0]?.[1];
    expect(formData?.get("expected_version_id")).toBe(VERSION_ID);
    expect(JSON.parse(String(formData?.get("payload"))).title).toBe(
      "Example service",
    );
  });

  it("omits expected_version_id for a first draft", async () => {
    const { action } = renderEditor({
      collection: "page-sections",
      identityKey: "hero",
      initialText: JSON.stringify(heroPayload),
      expectedVersionId: null,
    });

    expect(
      screen.getByRole("heading", { name: "Create first draft" }),
    ).toBeInTheDocument();
    const form = screen.getByLabelText("JSON payload").closest("form");
    expect(
      form?.querySelector('input[name="expected_version_id"]'),
    ).toBeNull();
    expect(screen.getByText(/first save omits/)).toBeInTheDocument();

    fireEvent.submit(form!);
    await waitFor(() => expect(action).toHaveBeenCalled());
    const formData = action.mock.calls[0]?.[1];
    expect(formData?.has("expected_version_id")).toBe(false);
    expect(
      JSON.parse(String(formData?.get("payload"))).payload.section_key,
    ).toBe("hero");
  });

  it("keeps the first-draft form and shows 422 field errors", async () => {
    const action = vi.fn<AdminFormAction>(async () => ({
      status: "error",
      issue: {
        kind: "validation",
        code: "validation_error",
        message: "Check the highlighted fields.",
        fields: { "data.payload.headline": "Enter a headline." },
      },
    }));

    renderEditor({
      collection: "page-sections",
      identityKey: "hero",
      initialText: JSON.stringify(heroPayload),
      expectedVersionId: null,
      action,
    });

    fireEvent.submit(screen.getByLabelText("JSON payload").closest("form")!);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "data.payload.headline",
      ),
    );
    expect(
      screen.getByRole("heading", { name: "Create first draft" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("JSON payload")).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows a read-only explanation when the role cannot edit", () => {
    renderEditor({ canEdit: false });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Your role cannot edit this draft.",
    );
    expect(
      screen.queryByRole("button", { name: "Save draft" }),
    ).toBeNull();
    expect(screen.queryByLabelText("JSON payload")).toBeNull();
  });

  it("updates the category field from the picker", () => {
    renderEditor({
      initialText: JSON.stringify({ ...payload, category_id: "" }),
    });

    fireEvent.change(screen.getByLabelText("Service category"), {
      target: { value: CATEGORY_ID },
    });

    const textarea = screen.getByLabelText("JSON payload") as HTMLTextAreaElement;
    expect(JSON.parse(textarea.value).category_id).toBe(CATEGORY_ID);
  });
});
