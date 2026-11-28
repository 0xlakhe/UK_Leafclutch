import type {
  Collection,
  CollectionData,
  ProofKind,
} from "./collections";

export type PayloadCheck =
  | { ok: true; data: CollectionData; value: Record<string, unknown> }
  | { ok: false; message: string; field?: string };

export type PayloadOptions = {
  /** Fixed page-section or legal key, where the collection has one. */
  key?: string | null;
  /** Proof-item kind, where the identity fixes it. */
  kind?: string | null;
};

const MAX_PAYLOAD_LENGTH = 200_000;

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function requiredString(
  value: Record<string, unknown>,
  field: string,
): string | null {
  const candidate = value[field];
  return typeof candidate === "string" && candidate.trim() ? candidate : null;
}

function requiredArray(
  value: Record<string, unknown>,
  field: string,
): unknown[] | null {
  const candidate = value[field];
  return Array.isArray(candidate) ? candidate : null;
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

function checkCollectionFields(
  value: Record<string, unknown>,
  collection: Collection,
  options: PayloadOptions,
): string | null {
  const requireString = (field: string, label = field): string | null => {
    if (requiredString(value, field)) {
      return null;
    }

    return `${label} is required.`;
  };

  const requireStringArray = (field: string, label = field): string | null => {
    const entries = requiredArray(value, field);

    if (!entries) {
      return `${label} must be an array.`;
    }

    return entries.every((entry) => typeof entry === "string")
      ? null
      : `${label} must contain only strings.`;
  };

  switch (collection) {
    case "page-sections": {
      if (!isRecord(value.payload)) {
        return "payload must be an object.";
      }

      const sectionKey = value.payload.section_key;

      if (typeof sectionKey !== "string" || !sectionKey.trim()) {
        return "payload.section_key is required.";
      }

      if (options.key && sectionKey !== options.key) {
        return `payload.section_key must match this fixed section key (${options.key}).`;
      }

      return null;
    }
    case "services": {
      const category = value.category_id;

      if (typeof category !== "string" || !isUuid(category)) {
        return "category_id must be a service-category id.";
      }

      return (
        requireString("title") ??
        requireString("short_description") ??
        null
      );
    }
    case "service-categories":
      return requireString("name");
    case "projects": {
      const media = requiredArray(value, "media");

      if (!media) {
        return "media must be an array.";
      }

      for (const [index, entry] of media.entries()) {
        if (!isRecord(entry)) {
          return `media[${index}] must be an object.`;
        }

        if (
          typeof entry.media_id !== "string" ||
          !isUuid(entry.media_id)
        ) {
          return `media[${index}].media_id must be a media id.`;
        }

        if (entry.role !== "cover" && entry.role !== "screenshot") {
          return `media[${index}].role must be cover or screenshot.`;
        }

        if (
          typeof entry.sort_order !== "number" ||
          !Number.isInteger(entry.sort_order) ||
          entry.sort_order < 0
        ) {
          return `media[${index}].sort_order must be a non-negative integer.`;
        }
      }

      return (
        requireString("title") ??
        requireString("client_need") ??
        requireString("work_done") ??
        requireStringArray("technologies") ??
        null
      );
    }
    case "proof-items": {
      if (!isRecord(value.payload)) {
        return "payload must be an object.";
      }

      const nested = value.payload;
      const kind = nested.kind;

      if (options.kind && kind !== options.kind) {
        return `payload.kind must match the fixed proof kind (${options.kind}).`;
      }

      if (
        kind !== "figure" &&
        kind !== "testimonial" &&
        kind !== "logo"
      ) {
        return "payload.kind must be figure, testimonial or logo.";
      }

      const requiredNested = (field: string): string | null =>
        requiredString(nested, field) ? null : `payload.${field} is required.`;

      if (kind === "figure") {
        return requiredNested("value") ?? requiredNested("label");
      }

      if (kind === "testimonial") {
        return (
          requiredNested("quote") ??
          requiredNested("attribution_name")
        );
      }

      return requiredNested("organisation_name");
    }
    case "faqs":
      return requireString("question") ?? requireString("answer");
    case "legal-pages": {
      const effectiveOn = value.effective_on;

      if (
        typeof effectiveOn !== "string" ||
        !/^\d{4}-\d{2}-\d{2}$/.test(effectiveOn)
      ) {
        return "effective_on must be a YYYY-MM-DD date.";
      }

      return requireString("title") ?? requireString("body");
    }
    case "products":
      return requireString("name") ?? requireString("summary");
    case "site-settings": {
      const email = requiredString(value, "contact_email");

      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        return "contact_email must be an email address.";
      }

      if (!requiredArray(value, "working_hours")) {
        return "working_hours must be an array.";
      }

      if (!requiredArray(value, "footer_links")) {
        return "footer_links must be an array.";
      }

      if (!isRecord(value.seo_defaults)) {
        return "seo_defaults must be an object.";
      }

      return (
        requireString("legal_name") ??
        requireString("country_of_incorporation") ??
        requireString("geographic_address") ??
        null
      );
    }
    default:
      return "Unknown collection.";
  }
}

/**
 * Local JSON editor checks. These catch syntax, the collection discriminator
 * and the obvious required fields before a request; FastAPI remains the
 * authority and returns 422 field errors for anything richer.
 */
export function validatePayloadText(
  text: string,
  collection: Collection,
  options: PayloadOptions = {},
): PayloadCheck {
  if (!text.trim()) {
    return { ok: false, message: "Paste a JSON payload before saving." };
  }

  if (text.length > MAX_PAYLOAD_LENGTH) {
    return {
      ok: false,
      message: `The payload is larger than ${MAX_PAYLOAD_LENGTH.toLocaleString("en-GB")} characters.`,
    };
  }

  let parsed: unknown;

  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    return {
      ok: false,
      message: "The payload is not valid JSON. Check the brackets, quotes and commas.",
    };
  }

  if (!isRecord(parsed)) {
    return { ok: false, message: "The payload must be a JSON object." };
  }

  if (parsed.collection !== collection) {
    return {
      ok: false,
      field: "data.collection",
      message: `The payload collection must be "${collection}".`,
    };
  }

  const fieldError = checkCollectionFields(parsed, collection, options);

  if (fieldError) {
    return { ok: false, message: fieldError };
  }

  return {
    ok: true,
    data: parsed as unknown as CollectionData,
    value: parsed,
  };
}

/**
 * Formatting is deliberately weaker than saving: it needs JSON syntax and the
 * collection discriminator, but not every required field, so an incomplete
 * draft can still be made readable.
 */
export function formatPayloadText(
  text: string,
  collection: Collection,
): { ok: true; text: string; value: Record<string, unknown> } | { ok: false; message: string } {
  if (!text.trim()) {
    return { ok: false, message: "Paste a JSON payload before formatting." };
  }

  if (text.length > MAX_PAYLOAD_LENGTH) {
    return {
      ok: false,
      message: `The payload is larger than ${MAX_PAYLOAD_LENGTH.toLocaleString("en-GB")} characters.`,
    };
  }

  let parsed: unknown;

  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    return {
      ok: false,
      message: "The payload is not valid JSON. Check the brackets, quotes and commas.",
    };
  }

  if (!isRecord(parsed)) {
    return { ok: false, message: "The payload must be a JSON object." };
  }

  if (parsed.collection !== collection) {
    return {
      ok: false,
      message: `The payload collection must be "${collection}".`,
    };
  }

  return {
    ok: true,
    text: JSON.stringify(parsed, null, 2),
    value: parsed,
  };
}

/** Update one field from a collection-specific affordance, such as a category. */
export function updatePayloadField(
  text: string,
  collection: Collection,
  field: string,
  value: unknown,
): { ok: true; text: string } | { ok: false; message: string } {
  let parsed: unknown;

  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    return { ok: false, message: "Fix the JSON syntax before changing this field." };
  }

  if (!isRecord(parsed)) {
    return { ok: false, message: "The payload must be a JSON object." };
  }

  if (typeof parsed.collection === "string" && parsed.collection !== collection) {
    return {
      ok: false,
      message: `The payload collection must be "${collection}".`,
    };
  }

  // A picker changes one field; required-field checks belong to save, so an
  // incomplete draft can still choose a category or a proof kind.
  parsed[field] = value;

  return { ok: true, text: JSON.stringify(parsed, null, 2) };
}

export function parseProofKind(value: string): ProofKind | null {
  return value === "figure" || value === "testimonial" || value === "logo"
    ? value
    : null;
}
