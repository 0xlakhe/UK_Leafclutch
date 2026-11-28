export type MediaVisibility = "public" | "private";

export const PUBLIC_IMAGE_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/avif",
] as const;

export const PRIVATE_EVIDENCE_TYPE = "application/pdf";

export const MEDIA_ACCEPT: Readonly<Record<MediaVisibility, string>> = {
  public: PUBLIC_IMAGE_TYPES.join(","),
  private: PRIVATE_EVIDENCE_TYPE,
};

export type MediaFieldIssue = { field: string; message: string };

export type MediaMetadataInput = {
  visibility: MediaVisibility;
  mimeType: string;
  byteSize: number;
  altText: string | null;
  originalFilename: string;
  checksum?: string | null;
  width?: number | null;
  height?: number | null;
};

export type MediaEditInput = {
  visibility: MediaVisibility;
  altText: string | null;
  originalFilename: string;
  width?: number | null;
  height?: number | null;
};

const CONTROL_CHARACTERS = /[\x00-\x1f\x7f]/;

function invalidFilename(value: string): string | null {
  if (!value) {
    return "Enter a file name.";
  }

  if (value.includes("/") || value.includes("\\") || CONTROL_CHARACTERS.test(value)) {
    return "Enter a file name without a path.";
  }

  if (value.length > 255) {
    return "The file name is too long.";
  }

  return null;
}

function invalidDimension(value: number | null | undefined): boolean {
  return value !== null && value !== undefined && (!Number.isInteger(value) || value <= 0);
}

function validateText(
  input: Pick<MediaEditInput, "visibility" | "altText" | "originalFilename">,
): MediaFieldIssue[] {
  const issues: MediaFieldIssue[] = [];

  const filename = invalidFilename(input.originalFilename?.trim() ?? "");

  if (filename) {
    issues.push({ field: "original_filename", message: filename });
  }

  const altText = input.altText?.trim() ?? "";

  if (input.visibility === "public" && !altText) {
    issues.push({
      field: "alt_text",
      message: "Alt text is required for public images.",
    });
  }

  if (altText.length > 1000) {
    issues.push({
      field: "alt_text",
      message: "Alt text must be at most 1000 characters.",
    });
  }

  return issues;
}

function validateDimensions(
  input: Pick<MediaEditInput, "width" | "height">,
): MediaFieldIssue[] {
  const issues: MediaFieldIssue[] = [];

  if (invalidDimension(input.width)) {
    issues.push({ field: "width", message: "Width must be a positive integer." });
  }

  if (invalidDimension(input.height)) {
    issues.push({ field: "height", message: "Height must be a positive integer." });
  }

  return issues;
}

/**
 * Mirrors the contract checks that shape the form: public media is an image with
 * alt text, private evidence is a PDF. Byte caps stay server-side because they
 * are deployment settings; FastAPI returns a field error before the browser is
 * asked to upload, and again when the upload completes.
 */
export function validateMediaMetadata(
  input: MediaMetadataInput,
): MediaFieldIssue[] {
  const issues: MediaFieldIssue[] = [...validateText(input)];

  const mimeType = input.mimeType?.trim().toLowerCase() ?? "";

  if (input.visibility === "public") {
    if (!(PUBLIC_IMAGE_TYPES as readonly string[]).includes(mimeType)) {
      issues.push({
        field: "mime_type",
        message: "Public media must be JPEG, PNG, WebP or AVIF.",
      });
    }
  } else if (mimeType !== PRIVATE_EVIDENCE_TYPE) {
    issues.push({
      field: "mime_type",
      message: "Private evidence must be a PDF.",
    });
  }

  if (!Number.isInteger(input.byteSize) || input.byteSize < 1) {
    issues.push({ field: "byte_size", message: "The file is empty." });
  }

  if (input.checksum !== undefined) {
    const checksum = input.checksum?.trim() ?? "";

    if (!checksum || checksum.length > 256) {
      issues.push({
        field: "checksum",
        message: "The upload checksum is missing. Upload the file again.",
      });
    }
  }

  issues.push(...validateDimensions(input));

  return issues;
}

/** Edits carry no new bytes, so type and size are not re-checked locally. */
export function validateMediaEdit(input: MediaEditInput): MediaFieldIssue[] {
  return [...validateText(input), ...validateDimensions(input)];
}
