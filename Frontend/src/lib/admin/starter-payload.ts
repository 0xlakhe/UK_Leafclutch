import type { components } from "@/lib/api/schema";

import { COLLECTION_MODEL } from "./collection-model.generated";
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
 * generated from the backend collection descriptor, not finished copy:
 * required values stay empty until someone fills them in, and FastAPI remains
 * the validator.
 */
function cloneJson<T>(value: unknown): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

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

      const starters = COLLECTION_MODEL.starters["page-sections"];
      return {
        collection: "page-sections",
        payload: cloneJson<SectionPayload>(starters[key]),
      };
    }
    case "legal-pages": {
      const key = options.key;

      if (!key || !isLegalPageKey(key)) {
        return null;
      }

      const starter = cloneJson<CollectionData>(
        COLLECTION_MODEL.starters["legal-pages"],
      );
      if (starter.collection !== "legal-pages") {
        return null;
      }
      return {
        ...starter,
        effective_on: options.today ?? defaultEffectiveOn(),
      };
    }
    case "site-settings":
      return cloneJson<CollectionData>(COLLECTION_MODEL.starters["site-settings"]);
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
