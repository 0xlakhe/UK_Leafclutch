"use server";

import {
  completeMediaUpload,
  createMediaUpload,
  deleteMedia,
  updateMedia,
} from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import {
  accept,
  finishApiFailure,
  FormDataReader,
  reject,
  runAdminAction,
  runAdminRequest,
} from "@/lib/admin/action-shell";
import {
  validateMediaMetadata,
  type MediaVisibility,
} from "@/lib/admin/media-rules";
import type { PresignUploadState } from "@/lib/admin/media-upload";

function readVisibility(value: string): MediaVisibility | null {
  return value === "public" || value === "private" ? value : null;
}

function revalidateMedia(id?: string): string[] {
  return ["/admin/media", ...(id ? [`/admin/media/${id}`] : [])];
}

function presignError(
  message: string,
  fields?: Record<string, string>,
  requestId?: string,
): PresignUploadState {
  return {
    status: "error",
    error: {
      message,
      ...(fields ? { fields } : {}),
      ...(requestId ? { requestId } : {}),
    },
  };
}

/**
 * Step one of the upload: FastAPI issues a short-lived Storage upload URL. The
 * browser then PUTs the bytes itself; no file passes through this action.
 */
export async function presignMediaUploadAction(
  _previous: PresignUploadState,
  formData: FormData,
): Promise<PresignUploadState> {
  return runAdminRequest(
    async (client) => {
      const form = new FormDataReader(formData);
      const filename = form.text("filename");
      const mimeType = form.text("mime_type").toLowerCase();
      const byteSize = form.integer("byte_size") ?? 0;
      const visibility = readVisibility(form.text("visibility"));
      const altText = form.optional("alt_text");

      if (!visibility) {
        return presignError(
          "Choose public or private visibility.",
          { visibility: "Choose public or private visibility." },
        );
      }

      const issues = validateMediaMetadata({
        visibility,
        mimeType,
        byteSize,
        altText,
        originalFilename: filename,
      });

      if (issues.length > 0) {
        return presignError(
          "Check the file before uploading.",
          Object.fromEntries(
            issues.map((issue) => [issue.field, issue.message]),
          ),
        );
      }

      const result = await createMediaUpload(client, {
        filename,
        mime_type: mimeType,
        byte_size: byteSize,
        visibility,
        alt_text: altText,
      });

      if (!result.ok) {
        const state = finishApiFailure(result.error);
        if (state.status === "error") {
          return presignError(
            state.issue.message,
            state.issue.fields,
            state.issue.requestId,
          );
        }
        return presignError("Could not start the upload.");
      }

      return {
        status: "ready",
        target: {
          uploadUrl: result.data.upload_url,
          method: result.data.method,
          headers: result.data.headers,
          bucket: result.data.bucket,
          objectKey: result.data.object_key,
          expiresAt: result.data.expires_at,
        },
        file: {
          filename,
          mimeType,
          byteSize,
          visibility,
          altText,
        },
      };
    },
    (state) =>
      state.status === "error"
        ? presignError(
            state.issue.message,
            state.issue.fields,
            state.issue.requestId,
          )
        : presignError("Could not start the upload."),
  );
}

export async function completeMediaUploadAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const visibility = readVisibility(form.text("visibility"));
      if (!visibility) {
        return reject("Check the highlighted fields.", {
          visibility: "Choose public or private visibility.",
        });
      }
      return accept({
        bucket: form.text("bucket"),
        objectKey: form.text("object_key"),
        originalFilename: form.text("original_filename"),
        mimeType: form.text("mime_type").toLowerCase(),
        byteSize: form.integer("byte_size") ?? 0,
        checksum: form.text("checksum"),
        altText: form.optional("alt_text"),
        visibility,
        width: form.integer("width"),
        height: form.integer("height"),
      });
    },
    execute: (client, input) =>
      completeMediaUpload(client, {
        bucket: input.bucket,
        object_key: input.objectKey,
        original_filename: input.originalFilename,
        mime_type: input.mimeType,
        byte_size: input.byteSize,
        checksum: input.checksum,
        width: input.width,
        height: input.height,
        alt_text: input.altText,
        visibility: input.visibility,
      }),
    success: () => ({
      message: "Media uploaded.",
      redirectTo: "/admin/media?notice=uploaded",
      revalidate: revalidateMedia(),
    }),
  });
}

export async function updateMediaAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      const visibility = readVisibility(form.text("visibility"));
      if (!visibility) {
        return reject("Check the highlighted fields.", {
          visibility: "Choose public or private visibility.",
        });
      }
      return accept({
        originalFilename: form.text("original_filename"),
        altText: form.optional("alt_text"),
        visibility,
        width: form.integer("width"),
        height: form.integer("height"),
      });
    },
    execute: (client, input) =>
      updateMedia(
        client,
        { path: { id } },
        {
          alt_text: input.altText,
          visibility: input.visibility,
          original_filename: input.originalFilename,
          width: input.width,
          height: input.height,
        },
      ),
    success: () => ({
      message: "Media metadata updated.",
      redirectTo: `/admin/media/${id}?notice=media-saved`,
      revalidate: revalidateMedia(id),
    }),
  });
}

export async function deleteMediaAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  return runAdminAction({
    formData,
    decode: (form) => {
      if (form.text("confirm") !== "yes") {
        return reject("Check the highlighted fields.", {
          confirm:
            "Confirm the delete. Media referenced by content cannot be deleted.",
        });
      }
      return accept(undefined);
    },
    execute: (client) => deleteMedia(client, { path: { id } }),
    success: () => ({
      message: "Media soft-deleted.",
      redirectTo: "/admin/media?notice=media-deleted",
      revalidate: revalidateMedia(id),
    }),
  });
}
