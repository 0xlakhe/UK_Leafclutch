import { describe, expect, it } from "vitest";

import {
  formatPayloadText,
  updatePayloadField,
  validatePayloadText,
} from "./payload";
import { CATEGORY_ID, MEDIA_ID } from "@/test/admin";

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

  it("requires the collection discriminator to match the route", () => {
    expect(
      validatePayloadText(
        JSON.stringify({ ...service, collection: "faqs" }),
        "services",
      ),
    ).toMatchObject({
      ok: false,
      field: "data.collection",
    });
  });

  it("catches the main required fields and category id", () => {
    expect(
      validatePayloadText(
        JSON.stringify({ collection: "services", title: "" }),
        "services",
      ),
    ).toMatchObject({ ok: false });

    expect(validatePayloadText(JSON.stringify(service), "services")).toMatchObject(
      { ok: true },
    );
  });

  it("checks a fixed page-section key against the payload", () => {
    const payload = {
      collection: "page-sections",
      payload: { section_key: "hero", headline: "Hello" },
    };

    expect(
      validatePayloadText(JSON.stringify(payload), "page-sections", {
        key: "hero",
      }).ok,
    ).toBe(true);

    expect(
      validatePayloadText(JSON.stringify(payload), "page-sections", {
        key: "about",
      }),
    ).toMatchObject({ ok: false, message: expect.stringContaining("payload.section_key") });
  });

  it("checks the fixed proof kind and the proof payload fields", () => {
    const payload = {
      collection: "proof-items",
      media_id: null,
      payload: { kind: "logo", organisation_name: "Example" },
    };

    expect(
      validatePayloadText(JSON.stringify(payload), "proof-items", {
        kind: "logo",
      }).ok,
    ).toBe(true);

    expect(
      validatePayloadText(JSON.stringify(payload), "proof-items", {
        kind: "figure",
      }),
    ).toMatchObject({ ok: false, message: expect.stringContaining("payload.kind") });
  });

  it("validates project media references and formats valid JSON", () => {
    const project = {
      collection: "projects",
      title: "Example project",
      client_need: "A need",
      work_done: "The work",
      technologies: ["TypeScript"],
      media: [
        { media_id: MEDIA_ID, role: "cover", sort_order: 0 },
      ],
    };

    const formatted = formatPayloadText(JSON.stringify(project), "projects");

    expect(formatted.ok).toBe(true);
    if (formatted.ok) {
      expect(formatted.text).toContain('\n  "title": "Example project"');
    }

    expect(
      validatePayloadText(
        JSON.stringify({
          ...project,
          media: [{ media_id: "nope", role: "cover", sort_order: 0 }],
        }),
        "projects",
      ),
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
});
