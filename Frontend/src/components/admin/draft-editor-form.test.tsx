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
import { CATEGORY_ID, VERSION_ID } from "@/test/admin";
import { fireEvent, render, screen } from "@/test/react";

const payload = {
  collection: "services",
  category_id: CATEGORY_ID,
  title: "Example service",
  short_description: "A short description.",
};

function renderEditor(
  overrides: {
    initialText?: string;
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
      collection="services"
      identityKey={null}
      identityKind={null}
      initialText={overrides.initialText ?? JSON.stringify(payload)}
      expectedVersionId={VERSION_ID}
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
