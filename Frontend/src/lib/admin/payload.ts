import type { Collection, CollectionData, ProofKind } from "./collections";

export type PayloadCheck =
  | { ok: true; data: CollectionData }
  | { ok: false; message: string; field?: string };

const MAX_PAYLOAD_LENGTH = 200_000;

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

export function validatePayloadText(
  text: string,
  collection: Collection,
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
    parsed = JSON.parse(text);
  } catch {
    return {
      ok: false,
      message:
        "The payload is not valid JSON. Check the brackets, quotes and commas.",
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

  // Only JSON syntax and the collection discriminator are checked locally.
  // FastAPI validates every field and returns 422 field errors.
  return { ok: true, data: parsed as unknown as CollectionData };
}

export function formatPayloadText(
  text: string,
  collection: Collection,
): { ok: true; text: string } | { ok: false; message: string } {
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
    parsed = JSON.parse(text);
  } catch {
    return {
      ok: false,
      message:
        "The payload is not valid JSON. Check the brackets, quotes and commas.",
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
    parsed = JSON.parse(text);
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

  // A picker changes one field; required-field checks belong to FastAPI, so
  // an incomplete draft can still choose a category or a proof kind.
  parsed[field] = value;

  return { ok: true, text: JSON.stringify(parsed, null, 2) };
}

export function parseProofKind(value: string): ProofKind | null {
  return value === "figure" || value === "testimonial" || value === "logo"
    ? value
    : null;
}
