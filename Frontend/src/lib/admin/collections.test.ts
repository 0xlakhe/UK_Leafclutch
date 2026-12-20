import { describe, expect, it } from "vitest";

import { TEST_ADMIN, TEST_EDITOR, VERSION_ID, itemDetail } from "@/test/admin";
import { collectionMeta, contentDeleteEligibility } from "./collections";

const editorSummary = { id: TEST_EDITOR.id, name: TEST_EDITOR.name };

describe("content delete eligibility", () => {
  it("lets an Admin delete any unpublished non-fixed item", () => {
    const services = collectionMeta("services");

    expect(
      contentDeleteEligibility(
        "Admin",
        itemDetail({ created_by: null, draft_state: "in_review" }),
        TEST_ADMIN.id,
        services,
      ),
    ).toEqual({ canDelete: true, refusal: null });
    expect(
      contentDeleteEligibility(
        "Admin",
        itemDetail({ created_by: editorSummary }),
        TEST_ADMIN.id,
        services,
      ),
    ).toEqual({ canDelete: true, refusal: null });
  });

  it("refuses fixed and published items for both roles", () => {
    const fixed = collectionMeta("page-sections");
    const services = collectionMeta("services");

    const fixedResult = contentDeleteEligibility(
      "Editor",
      itemDetail({ collection: "page-sections", created_by: editorSummary }),
      TEST_EDITOR.id,
      fixed,
    );
    expect(fixedResult.canDelete).toBe(false);
    expect(fixedResult.refusal).toContain("Page sections cannot be deleted");

    const publishedResult = contentDeleteEligibility(
      "Admin",
      itemDetail({ published_version_id: VERSION_ID }),
      TEST_ADMIN.id,
      services,
    );
    expect(publishedResult.canDelete).toBe(false);
    expect(publishedResult.refusal).toContain(
      "Unpublish this item before deleting it",
    );
  });

  it("lets an Editor delete only their own unreviewed draft", () => {
    const services = collectionMeta("services");

    expect(
      contentDeleteEligibility(
        "Editor",
        itemDetail({ created_by: editorSummary }),
        TEST_EDITOR.id,
        services,
      ),
    ).toEqual({ canDelete: true, refusal: null });

    const otherOwner = contentDeleteEligibility(
      "Editor",
      itemDetail({ created_by: { id: TEST_ADMIN.id, name: TEST_ADMIN.name } }),
      TEST_EDITOR.id,
      services,
    );
    expect(otherOwner.canDelete).toBe(false);
    expect(otherOwner.refusal).toContain(
      "Only the Editor who created this draft",
    );

    const nullCreator = contentDeleteEligibility(
      "Editor",
      itemDetail({ created_by: null }),
      TEST_EDITOR.id,
      services,
    );
    expect(nullCreator.canDelete).toBe(false);
    expect(nullCreator.refusal).toContain("no recorded creator");
  });

  it("refuses an Editor's in-review item while Admin may still delete it", () => {
    const services = collectionMeta("services");
    const item = itemDetail({
      created_by: editorSummary,
      draft_state: "in_review",
    });

    const editorResult = contentDeleteEligibility(
      "Editor",
      item,
      TEST_EDITOR.id,
      services,
    );
    expect(editorResult.canDelete).toBe(false);
    expect(editorResult.refusal).toContain("in review");

    expect(
      contentDeleteEligibility("Admin", item, TEST_ADMIN.id, services),
    ).toEqual({ canDelete: true, refusal: null });
  });
});
