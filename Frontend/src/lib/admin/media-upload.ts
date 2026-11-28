import type { MediaVisibility } from "./media-rules";

export type UploadTarget = {
  uploadUrl: string;
  method: "PUT";
  headers: Record<string, string>;
  bucket: string;
  objectKey: string;
  expiresAt: string;
};

export type UploadedFile = {
  filename: string;
  mimeType: string;
  byteSize: number;
  visibility: MediaVisibility;
  altText: string | null;
};

export type PresignError = {
  message: string;
  fields?: Record<string, string>;
  requestId?: string;
};

export type PresignUploadState =
  | { status: "idle" }
  | { status: "error"; error: PresignError }
  | { status: "ready"; target: UploadTarget; file: UploadedFile };

export const IDLE_PRESIGN_STATE: PresignUploadState = { status: "idle" };

export type PresignFormAction = (
  state: PresignUploadState,
  formData: FormData,
) => Promise<PresignUploadState>;

/**
 * The file bytes go straight to the Supabase Storage signed URL. The URL and
 * its headers were issued by FastAPI; no project secret, access token or BFF
 * secret is involved. This is the only browser-side network call in the admin
 * app and it never targets FastAPI.
 */
export async function putFileToSignedUrl(
  file: Blob,
  target: UploadTarget,
): Promise<void> {
  const response = await fetch(target.uploadUrl, {
    method: target.method,
    headers: target.headers,
    body: file,
  });

  if (!response.ok) {
    throw new Error(
      `Storage rejected the upload (status ${response.status}). Request a new upload link and try again.`,
    );
  }
}

/** SHA-256 hex, matching the checksum field the completion request expects. */
export async function sha256Hex(data: ArrayBuffer): Promise<string> {
  if (!globalThis.crypto?.subtle) {
    throw new Error(
      "This browser cannot checksum the file. Use a current browser and try again.",
    );
  }

  const digest = await globalThis.crypto.subtle.digest("SHA-256", data);

  return Array.from(new Uint8Array(digest), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

export type PixelSize = { width: number | null; height: number | null };

/** Images carry their natural size; a PDF has no pixel dimensions. */
export async function imageDimensions(file: Blob): Promise<PixelSize> {
  if (typeof createImageBitmap !== "function") {
    return { width: null, height: null };
  }

  try {
    const bitmap = await createImageBitmap(file);
    const size = { width: bitmap.width, height: bitmap.height };
    bitmap.close();
    return size;
  } catch {
    return { width: null, height: null };
  }
}
