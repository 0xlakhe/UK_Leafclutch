"use server";

import { redirect } from "next/navigation";

import { createMediaUpload } from "@/lib/api/services";
import type { AdminActionState } from "@/lib/admin/action-state";
import { beginContentAction, finishAction } from "@/lib/admin/action-guard";
import { issueFromError } from "@/lib/admin/issue";
import {
  validateMediaMetadata,
  type MediaVisibility,
} from "@/lib/admin/media-rules";
import type { PresignUploadState } from "@/lib/admin/media-upload";
import {
  DEFAULT_SERVICE_ACTION_API,
  handleCompleteMediaUpload,
  handleDeleteMedia,
  handleUpdateMedia,
} from "@/lib/admin/service-actions";

function readString(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
}

function readVisibility(value: string): MediaVisibility | null {
  return value === "public" || value === "private" ? value : null;
}

/** An empty number input means "not recorded". */
function readOptionalInteger(value: string): number | null {
  if (!value.trim()) {
    return null;
  }

  return Number.parseInt(value, 10);
}

function revalidateMedia(id?: string): string[] {
  return ["/admin/media", ...(id ? [`/admin/media/${id}`] : [])];
}

/**
 * Step one of the upload: FastAPI issues a short-lived Storage upload URL. The
 * browser then PUTs the bytes itself; no file passes through this action.
 */
export async function presignMediaUploadAction(
  _previous: PresignUploadState,
  formData: FormData,
): Promise<PresignUploadState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    if (begin.state.status === "error" && begin.state.issue.redirectTo) {
      redirect(begin.state.issue.redirectTo);
    }

    return {
      status: "error",
      error: {
        message:
          begin.state.status === "error"
            ? begin.state.issue.message
            : "Could not start the upload.",
      },
    };
  }

  const filename = readString(formData, "filename").trim();
  const mimeType = readString(formData, "mime_type").trim().toLowerCase();
  const byteSize = readOptionalInteger(readString(formData, "byte_size"));
  const visibility = readVisibility(readString(formData, "visibility"));
  const altText = readString(formData, "alt_text").trim() || null;

  if (!visibility) {
    return {
      status: "error",
      error: {
        message: "Choose public or private visibility.",
        fields: { visibility: "Choose public or private visibility." },
      },
    };
  }

  const issues = validateMediaMetadata({
    visibility,
    mimeType,
    byteSize: byteSize ?? 0,
    altText,
    originalFilename: filename,
  });

  if (issues.length > 0) {
    return {
      status: "error",
      error: {
        message: "Check the file before uploading.",
        fields: Object.fromEntries(
          issues.map((issue) => [issue.field, issue.message]),
        ),
      },
    };
  }

  const result = await createMediaUpload(begin.access.client, {
    filename,
    mime_type: mimeType,
    byte_size: byteSize as number,
    visibility,
    alt_text: altText,
  });

  if (!result.ok) {
    const issue = issueFromError(result.error);

    if (issue.redirectTo) {
      redirect(issue.redirectTo);
    }

    return {
      status: "error",
      error: {
        message: issue.message,
        fields: issue.fields,
        requestId: issue.requestId,
      },
    };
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
      byteSize: byteSize as number,
      visibility,
      altText,
    },
  };
}

export async function completeMediaUploadAction(
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const visibility = readVisibility(readString(formData, "visibility"));

  if (!visibility) {
    return finishAction({
      status: "error",
      issue: {
        kind: "validation",
        code: "validation_error",
        message: "Check the highlighted fields.",
        fields: { visibility: "Choose public or private visibility." },
      },
    });
  }

  const state = await handleCompleteMediaUpload({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    bucket: readString(formData, "bucket"),
    objectKey: readString(formData, "object_key"),
    originalFilename: readString(formData, "original_filename"),
    mimeType: readString(formData, "mime_type"),
    byteSize: readOptionalInteger(readString(formData, "byte_size")) ?? 0,
    checksum: readString(formData, "checksum"),
    altText: readString(formData, "alt_text") || null,
    visibility,
    width: readOptionalInteger(readString(formData, "width")),
    height: readOptionalInteger(readString(formData, "height")),
  });

  return finishAction(state, {
    redirectTo: "/admin/media?notice=uploaded",
    revalidate: revalidateMedia(),
  });
}

export async function updateMediaAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const visibility = readVisibility(readString(formData, "visibility"));

  if (!visibility) {
    return finishAction({
      status: "error",
      issue: {
        kind: "validation",
        code: "validation_error",
        message: "Check the highlighted fields.",
        fields: { visibility: "Choose public or private visibility." },
      },
    });
  }

  const state = await handleUpdateMedia({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    originalFilename: readString(formData, "original_filename"),
    altText: readString(formData, "alt_text") || null,
    visibility,
    width: readOptionalInteger(readString(formData, "width")),
    height: readOptionalInteger(readString(formData, "height")),
  });

  return finishAction(state, {
    redirectTo: `/admin/media/${id}?notice=media-saved`,
    revalidate: revalidateMedia(id),
  });
}

export async function deleteMediaAction(
  id: string,
  _previous: AdminActionState,
  formData: FormData,
): Promise<AdminActionState> {
  const begin = await beginContentAction();

  if (!begin.ok) {
    return finishAction(begin.state);
  }

  const state = await handleDeleteMedia({
    client: begin.access.client,
    api: DEFAULT_SERVICE_ACTION_API,
    role: begin.access.profile.role,
    id,
    confirmed: readString(formData, "confirm") === "yes",
  });

  return finishAction(state, {
    redirectTo: "/admin/media?notice=media-deleted",
    revalidate: revalidateMedia(id),
  });
}
