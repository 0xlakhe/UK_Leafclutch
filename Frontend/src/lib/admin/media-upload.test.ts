import { describe, expect, it, vi } from "vitest";

import {
  imageDimensions,
  putFileToSignedUrl,
  sha256Hex,
  type UploadTarget,
} from "./media-upload";

const target: UploadTarget = {
  uploadUrl: "https://storage.example.org/object/sign/media/a.png?token=abc",
  method: "PUT",
  headers: { "content-type": "image/png", "x-upsert": "false" },
  bucket: "media-public",
  objectKey: "a.png",
  expiresAt: "2026-11-29T12:00:00Z",
};

describe("browser media upload helpers", () => {
  it("PUTs the file bytes to the signed URL with the issued headers", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const file = new Blob(["image-bytes"], { type: "image/png" });
    await putFileToSignedUrl(file, target);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe(target.uploadUrl);
    expect(init.method).toBe("PUT");
    expect(init.headers).toEqual(target.headers);
    expect(init.body).toBe(file);

    vi.unstubAllGlobals();
  });

  it("reports a storage refusal without leaking the response body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("secret detail", { status: 403 })),
    );

    await expect(
      putFileToSignedUrl(new Blob(["x"]), target),
    ).rejects.toThrow("Storage rejected the upload (status 403)");

    vi.unstubAllGlobals();
  });

  it("checksums the file with SHA-256 hex", async () => {
    const data = new TextEncoder().encode("abc").buffer;

    await expect(sha256Hex(data)).resolves.toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
  });

  it("returns no dimensions when the browser cannot decode the image", async () => {
    await expect(imageDimensions(new Blob(["not-an-image"]))).resolves.toEqual({
      width: null,
      height: null,
    });
  });
});
