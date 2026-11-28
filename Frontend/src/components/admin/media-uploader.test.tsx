// @vitest-environment jsdom

import { describe, expect, it, vi } from "vitest";

import { waitFor } from "@testing-library/react";

import { MediaUploader } from "@/components/admin/media-uploader";
import { fireEvent, render, screen } from "@/test/react";
import type { PresignUploadState } from "@/lib/admin/media-upload";

const complete = async () => ({ status: "idle" as const });

function presignMock() {
  return vi.fn(
    async (state: PresignUploadState, formData: FormData) => {
      void state;
      void formData;
      return { status: "idle" as const };
    },
  );
}

function chooseFile(): File {
  const file = new File(["image-bytes"], "team.png", { type: "image/png" });
  const input = screen.getByLabelText("File");
  fireEvent.change(input, { target: { files: [file] } });
  return file;
}

function formElement(): HTMLFormElement {
  const form = document.querySelector("form");
  if (!form) {
    throw new Error("upload form not found");
  }
  return form;
}

describe("media uploader", () => {
  it("refuses to start without a file", () => {
    const presign = presignMock();
    render(<MediaUploader presignAction={presign} completeAction={complete} />);

    fireEvent.submit(formElement());

    expect(screen.getByRole("alert")).toHaveTextContent("Choose a file to upload.");
    expect(presign).not.toHaveBeenCalled();
  });

  it("requires alt text for a public image before requesting an upload URL", () => {
    const presign = presignMock();
    render(<MediaUploader presignAction={presign} completeAction={complete} />);

    chooseFile();
    fireEvent.submit(formElement());

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Alt text is required for public images.",
    );
    expect(presign).not.toHaveBeenCalled();
  });

  it("requests a presigned target with the file metadata and alt text", async () => {
    const presign = presignMock();
    render(<MediaUploader presignAction={presign} completeAction={complete} />);

    chooseFile();
    fireEvent.change(screen.getByLabelText(/Alt text/), {
      target: { value: "Team at a desk" },
    });
    fireEvent.submit(formElement());

    await waitFor(() => expect(presign).toHaveBeenCalledTimes(1));

    const formData = presign.mock.calls[0]?.[1];
    expect(formData).toBeInstanceOf(FormData);
    expect(formData?.get("filename")).toBe("team.png");
    expect(formData?.get("mime_type")).toBe("image/png");
    expect(formData?.get("visibility")).toBe("public");
    expect(formData?.get("alt_text")).toBe("Team at a desk");
    expect(formData?.get("byte_size")).toBe("11");
  });

  it("accepts a private PDF without alt text", () => {
    const presign = presignMock();
    render(<MediaUploader presignAction={presign} completeAction={complete} />);

    fireEvent.change(screen.getByLabelText("Upload visibility"), {
      target: { value: "private" },
    });
    fireEvent.change(screen.getByLabelText("File"), {
      target: {
        files: [
          new File(["pdf-bytes"], "evidence.pdf", {
            type: "application/pdf",
          }),
        ],
      },
    });
    fireEvent.submit(formElement());

    expect(screen.queryByRole("alert")).toBeNull();
    expect(
      screen.getByLabelText("Alt text (optional)"),
    ).toBeInTheDocument();
  });

  it("shows a presign error with its field messages and request id", async () => {
    const presign = vi.fn(
      async (): Promise<PresignUploadState> => ({
        status: "error",
        error: {
          message: "Check the file before uploading.",
          fields: { alt_text: "Alt text is required for public images." },
          requestId: "req-123",
        },
      }),
    );

    render(<MediaUploader presignAction={presign} completeAction={complete} />);

    chooseFile();
    fireEvent.change(screen.getByLabelText(/Alt text/), {
      target: { value: "Team" },
    });
    fireEvent.submit(formElement());

    await waitFor(() =>
      expect(
        screen.getByText("Check the file before uploading."),
      ).toBeInTheDocument(),
    );
    expect(screen.getByText(/req-123/)).toBeInTheDocument();
  });
});
