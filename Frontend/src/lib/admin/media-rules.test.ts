import { describe, expect, it } from "vitest";

import {
  MEDIA_ACCEPT,
  PUBLIC_IMAGE_TYPES,
  validateMediaEdit,
  validateMediaMetadata,
} from "./media-rules";

const base = {
  mimeType: "image/png",
  byteSize: 2048,
  altText: "Two people at a desk",
  originalFilename: "team.png",
  checksum: "a".repeat(64),
  width: 1200,
  height: 800,
};

describe("media metadata rules", () => {
  it("accepts a complete public image", () => {
    expect(validateMediaMetadata({ ...base, visibility: "public" })).toEqual([]);
  });

  it("requires alt text for a public image", () => {
    expect(
      validateMediaMetadata({ ...base, visibility: "public", altText: "   " }),
    ).toEqual([
      { field: "alt_text", message: "Alt text is required for public images." },
    ]);
  });

  it("refuses a public upload that is not an allowed image type", () => {
    expect(
      validateMediaMetadata({
        ...base,
        visibility: "public",
        mimeType: "application/pdf",
      }),
    ).toEqual([
      {
        field: "mime_type",
        message: "Public media must be JPEG, PNG, WebP or AVIF.",
      },
    ]);
  });

  it("accepts private PDF evidence without alt text", () => {
    expect(
      validateMediaMetadata({
        ...base,
        visibility: "private",
        mimeType: "application/pdf",
        altText: null,
        width: null,
        height: null,
      }),
    ).toEqual([]);
  });

  it("refuses private media that is not a PDF", () => {
    expect(
      validateMediaMetadata({
        ...base,
        visibility: "private",
        mimeType: "image/png",
        altText: null,
      }),
    ).toEqual([
      { field: "mime_type", message: "Private evidence must be a PDF." },
    ]);
  });

  it("reports a path in the file name, an empty file and bad dimensions", () => {
    const issues = validateMediaMetadata({
      ...base,
      visibility: "public",
      originalFilename: "../team.png",
      byteSize: 0,
      width: 0,
      height: 1.5,
    });

    expect(issues.map((issue) => issue.field)).toEqual([
      "original_filename",
      "byte_size",
      "width",
      "height",
    ]);
  });

  it("checks only text and dimensions when editing existing media", () => {
    expect(
      validateMediaEdit({
        visibility: "public",
        altText: "",
        originalFilename: "team.png",
        width: null,
        height: null,
      }),
    ).toEqual([
      { field: "alt_text", message: "Alt text is required for public images." },
    ]);

    expect(
      validateMediaEdit({
        visibility: "private",
        altText: null,
        originalFilename: "evidence.pdf",
        width: null,
        height: null,
      }),
    ).toEqual([]);
  });

  it("requires a checksum when one is expected and publishes the accept list", () => {
    expect(
      validateMediaMetadata({ ...base, visibility: "public", checksum: "" }),
    ).toEqual([
      {
        field: "checksum",
        message: "The upload checksum is missing. Upload the file again.",
      },
    ]);
    expect(MEDIA_ACCEPT.public).toBe(PUBLIC_IMAGE_TYPES.join(","));
    expect(MEDIA_ACCEPT.private).toBe("application/pdf");
  });
});
