import { describe, expect, it } from "vitest";

import { LEGAL_KEYS, PAGE_SECTION_KEYS } from "./collections";
import { validatePayloadText } from "./payload";
import { starterPayloadFor, starterPayloadText } from "./starter-payload";

const hero = {
  section_key: "hero",
  headline: "",
  introduction: null,
  primary_action: { label: "Enquire", href: "/#contact" },
  secondary_action: { label: "See work", href: "/#work" },
  media_id: null,
};

const otherSections: Record<string, unknown> = {
  proof_figures: { section_key: "proof_figures", heading: null },
  services: {
    section_key: "services",
    heading: null,
    introduction: null,
  },
  not_sure: {
    section_key: "not_sure",
    heading: "",
    body: "",
    action: null,
  },
  featured_work: {
    section_key: "featured_work",
    heading: null,
    introduction: null,
  },
  how_we_work: {
    section_key: "how_we_work",
    heading: null,
    introduction: null,
    stages: [],
    code_ownership_note: null,
    security_note: null,
    uk_hours_note: null,
  },
  about: {
    section_key: "about",
    heading: null,
    body: "",
    media_id: null,
  },
  testimonials: {
    section_key: "testimonials",
    heading: null,
    introduction: null,
  },
  faqs: {
    section_key: "faqs",
    heading: null,
    introduction: null,
  },
  contact: {
    section_key: "contact",
    heading: null,
    introduction: null,
    response_time_text: null,
    what_happens_next: null,
    calendar_link: null,
  },
};

describe("fixed and singleton starter payloads", () => {
  it("returns the exact hero starter", () => {
    expect(starterPayloadFor("page-sections", { key: "hero" })).toEqual({
      collection: "page-sections",
      payload: hero,
    });
  });

  it("covers every seeded page section with a locally valid shape", () => {
    expect(PAGE_SECTION_KEYS).toHaveLength(10);

    for (const key of PAGE_SECTION_KEYS) {
      const payload = starterPayloadFor("page-sections", { key });
      const text = starterPayloadText("page-sections", { key });

      expect(payload).toEqual({
        collection: "page-sections",
        payload: key === "hero" ? hero : otherSections[key],
      });
      expect(text).not.toBeNull();
      expect(
        validatePayloadText(text ?? "", "page-sections", { key }),
      ).toMatchObject({ ok: true });
    }
  });

  it("returns a neutral shape for every seeded legal page", () => {
    expect(LEGAL_KEYS).toHaveLength(4);

    for (const key of LEGAL_KEYS) {
      const payload = starterPayloadFor("legal-pages", {
        key,
        today: "2026-11-29",
      });

      expect(payload).toEqual({
        collection: "legal-pages",
        title: "",
        body: "",
        effective_on: "2026-11-29",
      });
    }
  });

  it("returns the site-settings singleton shape under its collection key", () => {
    const payload = starterPayloadFor("site-settings", { key: "site" });

    expect(payload).toEqual({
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
  });

  it("does not offer a starter for collections with a create form or unknown keys", () => {
    expect(starterPayloadFor("services")).toBeNull();
    expect(starterPayloadFor("page-sections", { key: "unknown" })).toBeNull();
    expect(starterPayloadFor("page-sections")).toBeNull();
    expect(starterPayloadFor("legal-pages", { key: "unknown" })).toBeNull();
    expect(starterPayloadFor("legal-pages")).toBeNull();
  });

  it("local validation still blocks empty required values, as FastAPI would", () => {
    const settings = starterPayloadText("site-settings", { key: "site" });
    const legal = starterPayloadText("legal-pages", {
      key: "privacy",
      today: "2026-11-29",
    });

    expect(validatePayloadText(settings ?? "", "site-settings")).toMatchObject({
      ok: false,
    });
    expect(validatePayloadText(legal ?? "", "legal-pages")).toMatchObject({
      ok: false,
    });
  });
});
