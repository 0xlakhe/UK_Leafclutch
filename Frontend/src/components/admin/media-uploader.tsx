"use client";

import { useActionState, useEffect, useRef, useState } from "react";

import { AdminActionFeedback } from "@/components/admin/admin-action-form";
import { SubmitButton } from "@/components/submit-button";
import {
  IDLE_ACTION_STATE,
  type AdminFormAction,
} from "@/lib/admin/action-state";
import {
  MEDIA_ACCEPT,
  validateMediaMetadata,
  type MediaVisibility,
} from "@/lib/admin/media-rules";
import {
  IDLE_PRESIGN_STATE,
  imageDimensions,
  putFileToSignedUrl,
  sha256Hex,
  type PresignFormAction,
} from "@/lib/admin/media-upload";

type UploadOutcome =
  | {
      objectKey: string;
      status: "ready";
      checksum: string;
      width: number | null;
      height: number | null;
    }
  | { objectKey: string; status: "error"; message: string };

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

const LABEL_CLASS = "block text-sm font-medium";

export function MediaUploader({
  presignAction,
  completeAction,
}: {
  presignAction: PresignFormAction;
  completeAction: AdminFormAction;
}) {
  const [presignState, presignFormAction] = useActionState(
    presignAction,
    IDLE_PRESIGN_STATE,
  );
  const [completeState, completeFormAction] = useActionState(
    completeAction,
    IDLE_ACTION_STATE,
  );
  const [file, setFile] = useState<File | null>(null);
  const [visibility, setVisibility] = useState<MediaVisibility>("public");
  const [altText, setAltText] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<UploadOutcome | null>(null);
  const uploadFile = useRef<File | null>(null);

  const readyState = presignState.status === "ready" ? presignState : null;
  const current =
    readyState && outcome?.objectKey === readyState.target.objectKey
      ? outcome
      : null;

  useEffect(() => {
    const selected = uploadFile.current;

    if (presignState.status !== "ready" || !selected) {
      return;
    }

    const target = presignState.target;
    let cancelled = false;

    void (async () => {
      try {
        await putFileToSignedUrl(selected, target);
        const checksum = await sha256Hex(await selected.arrayBuffer());
        const size = await imageDimensions(selected);

        if (!cancelled) {
          setOutcome({
            objectKey: target.objectKey,
            status: "ready",
            checksum,
            width: size.width,
            height: size.height,
          });
        }
      } catch (error) {
        if (!cancelled) {
          setOutcome({
            objectKey: target.objectKey,
            status: "error",
            message:
              error instanceof Error
                ? error.message
                : "The upload failed. Request a new link and try again.",
          });
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [presignState]);

  return (
    <section
      aria-labelledby="media-upload-heading"
      className="space-y-4 rounded-xl border border-border bg-card p-4"
    >
      <div className="space-y-1">
        <h2 id="media-upload-heading" className="text-lg font-semibold">
          Upload media
        </h2>
        <p className="text-sm text-muted">
          The file goes straight to Supabase Storage using a two-hour signed
          upload URL issued by FastAPI. The browser never receives a project
          secret. Public media must be an image with alt text; private evidence
          must be a PDF.
        </p>
      </div>

      <form
        action={presignFormAction}
        className="grid gap-4 sm:grid-cols-2"
        onSubmit={(event) => {
          setLocalError(null);

          if (!file) {
            event.preventDefault();
            setLocalError("Choose a file to upload.");
            return;
          }

          const issues = validateMediaMetadata({
            visibility,
            mimeType: file.type,
            byteSize: file.size,
            altText,
            originalFilename: file.name,
          });

          if (issues.length > 0) {
            event.preventDefault();
            setLocalError(issues[0]?.message ?? "Check the file and try again.");
            return;
          }

          // Pin the exact bytes the signed URL was issued for. Changing the
          // input afterwards must not send different bytes to that object key.
          uploadFile.current = file;
        }}
      >
        <div className="space-y-1.5 sm:col-span-2">
          <label htmlFor="upload-file" className={LABEL_CLASS}>
            File
          </label>
          <input
            id="upload-file"
            type="file"
            accept={MEDIA_ACCEPT[visibility]}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setLocalError(null);
            }}
            className={INPUT_CLASS}
          />
          {file ? (
            <p className="text-xs text-muted">
              {file.name} · {Math.max(1, Math.round(file.size / 1024))} KB ·{" "}
              {file.type || "unknown type"}
            </p>
          ) : null}
          <input type="hidden" name="filename" value={file?.name ?? ""} />
          <input type="hidden" name="mime_type" value={file?.type ?? ""} />
          <input
            type="hidden"
            name="byte_size"
            value={file ? String(file.size) : ""}
          />
        </div>

        <div className="space-y-1.5">
          <label htmlFor="upload-visibility" className={LABEL_CLASS}>
            Upload visibility
          </label>
          <select
            id="upload-visibility"
            name="visibility"
            value={visibility}
            onChange={(event) =>
              setVisibility(event.target.value as MediaVisibility)
            }
            className={INPUT_CLASS}
          >
            <option value="public">Public — site image</option>
            <option value="private">Private — approval evidence</option>
          </select>
        </div>

        <div className="space-y-1.5">
          <label htmlFor="upload-alt" className={LABEL_CLASS}>
            Alt text {visibility === "public" ? "(required)" : "(optional)"}
          </label>
          <input
            id="upload-alt"
            name="alt_text"
            maxLength={1000}
            value={altText}
            onChange={(event) => setAltText(event.target.value)}
            className={INPUT_CLASS}
          />
        </div>

        <div className="space-y-3 sm:col-span-2">
          <SubmitButton pendingLabel="Issuing upload link…">
            Start upload
          </SubmitButton>
          {localError ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-300">
              {localError}
            </p>
          ) : null}
          {presignState.status === "error" ? (
            <div
              role="alert"
              className="space-y-1 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
            >
              <p>{presignState.error.message}</p>
              {presignState.error.fields ? (
                <ul className="list-disc pl-5">
                  {Object.entries(presignState.error.fields).map(
                    ([field, message]) => (
                      <li key={field}>
                        <span className="font-mono text-xs">{field}</span>:{" "}
                        {message}
                      </li>
                    ),
                  )}
                </ul>
              ) : null}
              {presignState.error.requestId ? (
                <p className="text-xs">
                  Request id:{" "}
                  <span className="font-mono break-all">
                    {presignState.error.requestId}
                  </span>
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      </form>

      {readyState ? (
        <div className="space-y-3">
          <p aria-live="polite" className="text-sm">
            {!current
              ? "Uploading the file bytes to storage…"
              : current.status === "ready"
                ? "The file is in storage. Save the metadata record to finish."
                : current.message}
          </p>

          {current?.status === "error" ? (
            <p className="text-sm text-muted">
              Start the upload again to request a fresh signed URL.
            </p>
          ) : null}

          {current?.status === "ready" ? (
            <form action={completeFormAction} className="space-y-3">
              <p className="text-sm text-muted">
                {readyState.file.filename} ·{" "}
                {readyState.file.visibility === "public"
                  ? "public image"
                  : "private evidence"}
              </p>
              <input
                type="hidden"
                name="bucket"
                value={readyState.target.bucket}
              />
              <input
                type="hidden"
                name="object_key"
                value={readyState.target.objectKey}
              />
              <input
                type="hidden"
                name="original_filename"
                value={readyState.file.filename}
              />
              <input
                type="hidden"
                name="mime_type"
                value={readyState.file.mimeType}
              />
              <input
                type="hidden"
                name="byte_size"
                value={String(readyState.file.byteSize)}
              />
              <input type="hidden" name="checksum" value={current.checksum} />
              <input
                type="hidden"
                name="width"
                value={current.width ? String(current.width) : ""}
              />
              <input
                type="hidden"
                name="height"
                value={current.height ? String(current.height) : ""}
              />
              <input
                type="hidden"
                name="alt_text"
                value={readyState.file.altText ?? ""}
              />
              <input
                type="hidden"
                name="visibility"
                value={readyState.file.visibility}
              />
              <SubmitButton pendingLabel="Saving media record…">
                Save media record
              </SubmitButton>
              <AdminActionFeedback state={completeState} />
            </form>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
