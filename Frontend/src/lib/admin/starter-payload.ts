import type { components } from "@/lib/api/schema";

import {
  LEGAL_KEYS,
  PAGE_SECTION_KEYS,
  type Collection,
  type CollectionData,
} from "./collections";

type PageSectionKey = (typeof PAGE_SECTION_KEYS)[number];
type LegalPageKey = (typeof LEGAL_KEYS)[number];
type SectionPayload = components["schemas"]["SectionPayload"];

/**
 * Neutral starter shapes for the seeded fixed/singleton collections. They are
 * valid JSON shapes for the editor, not finished copy: required values stay
 * empty until someone fills them in, and FastAPI remains the validator.
 */
const PAGE_SECTION_STARTERS: Readonly<Record<PageSectionKey, SectionPayload>> = {
  hero: {
    section_key: "hero",
    headline: "",
    introduction: null,
    primary_action: { label: "Enquire", href: "/#contact" },
    secondary_action: { label: "See work", href: "/#work" },
    media_id: null,
  },
  proof_figures: {
    section_key: "proof_figures",
    heading: null,
  },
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

const SITE_SETTINGS_STARTER: CollectionData = {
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
};

function isPageSectionKey(value: string): value is PageSectionKey {
  return (PAGE_SECTION_KEYS as readonly string[]).includes(value);
}

function isLegalPageKey(value: string): value is LegalPageKey {
  return (LEGAL_KEYS as readonly string[]).includes(value);
}

function defaultEffectiveOn(): string {
  return new Date().toISOString().slice(0, 10);
}

export type StarterPayloadOptions = {
  /** The fixed identity key, such as a page-section or legal-page key. */
  key?: string | null;
  /** Override the legal-page effective date; defaults to today (UTC). */
  today?: string;
};

/**
 * Return a starter payload for a fixed or singleton collection, or null when
 * the collection needs a real create form or the identity key is unknown.
 */
export function starterPayloadFor(
  collection: Collection,
  options: StarterPayloadOptions = {},
): CollectionData | null {
  switch (collection) {
    case "page-sections": {
      const key = options.key;

      if (!key || !isPageSectionKey(key)) {
        return null;
      }

      return {
        collection: "page-sections",
        payload: PAGE_SECTION_STARTERS[key],
      };
    }
    case "legal-pages": {
      const key = options.key;

      if (!key || !isLegalPageKey(key)) {
        return null;
      }

      return {
        collection: "legal-pages",
        title: "",
        body: "",
        effective_on: options.today ?? defaultEffectiveOn(),
      };
    }
    case "site-settings":
      return SITE_SETTINGS_STARTER;
    default:
      return null;
  }
}

/** The editor's JSON text for a starter payload, or null when there is none. */
export function starterPayloadText(
  collection: Collection,
  options: StarterPayloadOptions = {},
): string | null {
  const payload = starterPayloadFor(collection, options);

  return payload ? JSON.stringify(payload, null, 2) : null;
}
