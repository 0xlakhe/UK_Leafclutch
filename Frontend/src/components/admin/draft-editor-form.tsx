"use client";

import Link from "next/link";
import { useActionState, useRef, useState } from "react";

import { SubmitButton } from "@/components/submit-button";
import {
  IDLE_ACTION_STATE,
  type AdminFormAction,
} from "@/lib/admin/action-state";
import {
  collectionMeta,
  type Collection,
} from "@/lib/admin/collections";
import { AdminActionFeedback } from "@/components/admin/admin-action-form";
import {
  formatPayloadText,
  updatePayloadField,
  validatePayloadText,
} from "@/lib/admin/payload";

const TEXTAREA_CLASS =
  "block min-h-80 w-full rounded-md border border-border bg-background px-3 py-2 font-mono text-sm leading-6 focus-visible:outline-2 focus-visible:outline-offset-2";

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

function readField(text: string, field: string): string {
  try {
    const parsed = JSON.parse(text) as unknown;

    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const value = (parsed as Record<string, unknown>)[field];
      return typeof value === "string" ? value : "";
    }
  } catch {
    return "";
  }

  return "";
}

function mediaReferences(
  text: string,
  collection: Collection,
): { label: string; value: string }[] {
  try {
    const parsed = JSON.parse(text) as unknown;

    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return [];
    }

    const value = parsed as Record<string, unknown>;

    if (collection === "projects" && Array.isArray(value.media)) {
      return value.media.flatMap((entry, index) => {
        if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
          return [];
        }

        const media = entry as Record<string, unknown>;
        return [
          {
            label: `media[${index}] ${String(media.role ?? "unknown")} · order ${String(media.sort_order ?? "?")}`,
            value: String(media.media_id ?? ""),
          },
        ];
      });
    }

    const field =
      collection === "proof-items"
        ? "media_id"
        : collection === "products"
          ? "cover_media_id"
          : collection === "services"
            ? "icon_media_id"
            : null;

    if (field && typeof value[field] === "string" && value[field]) {
      return [{ label: field, value: value[field] }];
    }
  } catch {
    return [];
  }

  return [];
}

export function DraftEditorForm({
  collection,
  identityKey,
  identityKind,
  initialText,
  expectedVersionId,
  canEdit,
  categoryOptions = [],
  action,
  reloadHref,
}: {
  collection: Collection;
  identityKey?: string | null;
  identityKind?: string | null;
  initialText: string;
  expectedVersionId: string | null;
  canEdit: boolean;
  categoryOptions?: { id: string; label: string }[];
  action: AdminFormAction;
  reloadHref: string;
}) {
  const meta = collectionMeta(collection);
  const firstDraft = expectedVersionId === null;
  const [text, setText] = useState(initialText);
  const [localError, setLocalError] = useState<string | null>(null);
  const [formatNotice, setFormatNotice] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [state, formAction] = useActionState(action, IDLE_ACTION_STATE);
  const media = mediaReferences(text, collection);
  const categoryValue = meta.categoryField ? readField(text, meta.categoryField) : "";

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    const checked = validatePayloadText(text, collection, {
      key: identityKey,
      kind: identityKind,
    });

    if (!checked.ok) {
      event.preventDefault();
      setLocalError(checked.message);
      textareaRef.current?.focus();
    }
  }

  function handleFormat() {
    const formatted = formatPayloadText(text, collection);

    if (!formatted.ok) {
      setLocalError(formatted.message);
      setFormatNotice(null);
      textareaRef.current?.focus();
      return;
    }

    setText(formatted.text);
    setLocalError(null);
    setFormatNotice("JSON formatted. Review it, then save the draft.");
  }

  function handleCategoryChange(value: string) {
    if (!meta.categoryField) {
      return;
    }

    const updated = updatePayloadField(text, collection, meta.categoryField, value);

    if (!updated.ok) {
      setLocalError(updated.message);
      return;
    }

    setText(updated.text);
    setLocalError(null);
  }

  if (!canEdit) {
    return (
      <section
        aria-labelledby="draft-editor-heading"
        className="space-y-3 rounded-xl border border-border bg-card p-6"
      >
        <h2 id="draft-editor-heading" className="text-lg font-semibold">
          Draft payload
        </h2>
        <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
          Your role cannot edit this draft.
        </p>
        <pre className="max-h-[28rem] overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-5">
          {text}
        </pre>
      </section>
    );
  }

  return (
    <section
      aria-labelledby="draft-editor-heading"
      className="space-y-4 rounded-xl border border-border bg-card p-6"
    >
      <div className="space-y-1">
        <h2 id="draft-editor-heading" className="text-lg font-semibold">
          {firstDraft ? "Create first draft" : "Draft payload"}
        </h2>
        <p className="text-sm text-muted">
          {firstDraft
            ? "This starter shape is not finished content. Fill the required values, then save; the first save creates version 1."
            : "JSON is validated here for syntax and required fields; FastAPI remains authoritative and returns 422 field errors."}
        </p>
      </div>

      {meta.categoryField ? (
        <div className="space-y-1.5">
          <label htmlFor="draft-category" className="block text-sm font-medium">
            Service category
          </label>
          <select
            id="draft-category"
            value={categoryValue}
            onChange={(event) => handleCategoryChange(event.target.value)}
            className={INPUT_CLASS}
          >
            <option value="">
              {collection === "services" ? "Choose a category" : "None"}
            </option>
            {categoryOptions.map((option) => (
              <option key={option.id} value={option.id}>
                {option.label}
              </option>
            ))}
          </select>
          <p className="text-xs text-muted">
            Updates <span className="font-mono">{meta.categoryField}</span> in the
            JSON below. Category labels use the live slug until the typed media
            and category pickers arrive.
          </p>
        </div>
      ) : null}

      {collection === "page-sections" && identityKey ? (
        <p className="rounded-md border border-border bg-background p-3 text-sm">
          This section has the fixed key{" "}
          <span className="font-mono">{identityKey}</span>. The payload&apos;s{" "}
          <span className="font-mono">section_key</span> must match it.
        </p>
      ) : null}

      {collection === "proof-items" && identityKind ? (
        <p className="rounded-md border border-border bg-background p-3 text-sm">
          The proof kind is fixed on the identity as{" "}
          <span className="font-mono">{identityKind}</span>. The payload&apos;s{" "}
          <span className="font-mono">payload.kind</span> must match it.
        </p>
      ) : null}

      {collection === "legal-pages" && identityKey ? (
        <p className="rounded-md border border-border bg-background p-3 text-sm">
          This legal page has the fixed key{" "}
          <span className="font-mono">{identityKey}</span>. The four keys are{" "}
          <span className="font-mono">privacy</span>,{" "}
          <span className="font-mono">cookies</span>,{" "}
          <span className="font-mono">terms</span> and{" "}
          <span className="font-mono">accessibility</span>. Legal pages cannot be
          created or deleted.
        </p>
      ) : null}

      {collection === "site-settings" ? (
        <p className="rounded-md border border-border bg-background p-3 text-sm">
          Site settings is the singleton{" "}
          <span className="font-mono">{identityKey ?? "site"}</span>. It cannot be
          created again, deleted or reordered.
          {firstDraft
            ? " The starter is a valid shape, not a finished record: fill the required company details and contact email before the API accepts the draft."
            : null}
        </p>
      ) : null}

      <form action={formAction} onSubmit={handleSubmit} className="space-y-3">
        {expectedVersionId ? (
          <input
            type="hidden"
            name="expected_version_id"
            value={expectedVersionId}
          />
        ) : null}
        <input type="hidden" name="identity_key" value={identityKey ?? ""} />
        <input type="hidden" name="identity_kind" value={identityKind ?? ""} />
        <div className="space-y-1.5">
          <label htmlFor="draft-payload" className="block text-sm font-medium">
            JSON payload
          </label>
          <textarea
            id="draft-payload"
            ref={textareaRef}
            name="payload"
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              setLocalError(null);
              setFormatNotice(null);
            }}
            spellCheck={false}
            required
            aria-invalid={localError ? true : undefined}
            aria-describedby={
              localError ? "draft-payload-error" : "draft-payload-hint"
            }
            className={TEXTAREA_CLASS}
          />
          <p id="draft-payload-hint" className="text-xs text-muted">
            {firstDraft ? (
              <>
                The first save omits <span className="font-mono">If-Match</span>{" "}
                and <span className="font-mono">expected_version_id</span> because
                there is no current draft.
              </>
            ) : (
              <>
                Saves with <span className="font-mono">If-Match</span> and{" "}
                <span className="font-mono">expected_version_id</span> set to{" "}
                <span className="font-mono break-all">{expectedVersionId}</span>.
              </>
            )}
          </p>
          {localError ? (
            <p
              id="draft-payload-error"
              role="alert"
              className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-950 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
            >
              {localError}
            </p>
          ) : null}
          {formatNotice ? (
            <p role="status" className="text-sm text-muted">
              {formatNotice}
            </p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SubmitButton
            pendingLabel={firstDraft ? "Creating first draft…" : "Saving draft…"}
          >
            {firstDraft ? "Create first draft" : "Save draft"}
          </SubmitButton>
          <button
            type="button"
            onClick={handleFormat}
            className="inline-flex min-h-11 items-center rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-background focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            Format JSON
          </button>
        </div>

        <AdminActionFeedback state={state} reloadHref={reloadHref} />
      </form>

      {media.length > 0 ||
      collection === "projects" ||
      collection === "proof-items" ? (
        <div className="space-y-2 rounded-md border border-border bg-background p-3">
          <h3 className="text-sm font-semibold">Media references</h3>
          {media.length > 0 ? (
            <ul className="space-y-1 text-xs">
              {media.map((entry) => (
                <li key={`${entry.label}-${entry.value}`} className="break-all">
                  <span className="text-muted">{entry.label}:</span>{" "}
                  <span className="font-mono">{entry.value || "missing id"}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted">
              No media reference is set in this draft.
            </p>
          )}
          <p className="text-xs text-muted">
            These are media-library IDs from{" "}
            <Link
              href="/admin/media"
              className="underline underline-offset-4"
            >
              Media
            </Link>
            . This JSON editor does not offer a picker and never invents a media
            record.
          </p>
        </div>
      ) : null}
    </section>
  );
}
