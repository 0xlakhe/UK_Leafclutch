import { describe, expect, it } from "vitest";

import {
  formatPayloadText,
  parseProofKind,
  updatePayloadField,
  validatePayloadText,
} from "./payload";
import { CATEGORY_ID } from "@/test/admin";

const service = {
  collection: "services",
  category_id: CATEGORY_ID,
  title: "Example service",
  short_description: "A short description.",
};

describe("JSON payload validation", () => {
  it("rejects invalid JSON and non-object payloads", () => {
    expect(validatePayloadText("{", "services")).toMatchObject({
      ok: false,
    });
    expect(validatePayloadText("[]", "services")).toMatchObject({
      ok: false,
      message: "The payload must be a JSON object.",
    });
  });

  it("requires only the collection discriminator locally", () => {
    expect(
      validatePayloadText(
        JSON.stringify({ ...service, collection: "faqs" }),
        "services",
      ),
    ).toMatchObject({
      ok: false,
      field: "data.collection",
    });

    expect(
      validatePayloadText(
        JSON.stringify({ collection: "services", title: "" }),
        "services",
      ),
    ).toMatchObject({ ok: true });
    expect(validatePayloadText(JSON.stringify(service), "services")).toMatchObject(
      { ok: true },
    );
  });

  it("formats valid JSON and rejects a mismatched collection", () => {
    const project = {
      collection: "projects",
      title: "Example project",
    };

    const formatted = formatPayloadText(JSON.stringify(project), "projects");

    expect(formatted.ok).toBe(true);
    if (formatted.ok) {
      expect(formatted.text).toContain('\n  "title": "Example project"');
    }

    expect(
      formatPayloadText(JSON.stringify({ ...project, collection: "faqs" }), "projects"),
    ).toMatchObject({ ok: false });
  });

  it("updates a category field from the picker without losing JSON", () => {
    const updated = updatePayloadField(
      JSON.stringify(service),
      "services",
      "category_id",
      CATEGORY_ID,
    );

    expect(updated.ok).toBe(true);
    if (updated.ok) {
      expect(JSON.parse(updated.text).category_id).toBe(CATEGORY_ID);
    }
  });

  it("parses only known proof kinds", () => {
    expect(parseProofKind("figure")).toBe("figure");
    expect(parseProofKind("logo")).toBe("logo");
    expect(parseProofKind("")).toBeNull();
    expect(parseProofKind("bogus")).toBeNull();
  });
});
