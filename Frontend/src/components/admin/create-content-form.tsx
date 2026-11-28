"use client";

import { useActionState, useRef, useState } from "react";

import { SubmitButton } from "@/components/submit-button";
import {
  IDLE_ACTION_STATE,
  type AdminFormAction,
} from "@/lib/admin/action-state";
import { AdminActionFeedback } from "@/components/admin/admin-action-form";
import {
  collectionMeta,
  PROOF_KINDS,
  type Collection,
  type ProofKind,
} from "@/lib/admin/collections";
import {
  formatPayloadText,
  updatePayloadField,
  validatePayloadText,
} from "@/lib/admin/payload";

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2";

const TEXTAREA_CLASS =
  "block min-h-64 w-full rounded-md border border-border bg-background px-3 py-2 font-mono text-xs leading-5 focus-visible:outline-2 focus-visible:outline-offset-2";

function templateFor(collection: Collection, kind: ProofKind): unknown {
  switch (collection) {
    case "services":
      return {
        collection,
        category_id: "",
        title: "",
        short_description: "",
      };
    case "service-categories":
      return { collection, name: "" };
    case "projects":
      return {
        collection,
        title: "",
        client_need: "",
        work_done: "",
        technologies: [],
        service_category_id: null,
        media: [],
      };
    case "proof-items":
      return {
        collection,
        media_id: null,
        payload:
          kind === "figure"
            ? { kind, value: "", label: "" }
            : kind === "testimonial"
              ? { kind, quote: "", attribution_name: "" }
              : { kind, organisation_name: "" },
      };
    case "faqs":
      return { collection, question: "", answer: "" };
    case "products":
      return { collection, name: "", summary: "" };
    default:
      return { collection };
  }
}

export function CreateContentForm({
  collection,
  action,
  categoryOptions = [],
}: {
  collection: Collection;
  action: AdminFormAction;
  categoryOptions?: { id: string; label: string }[];
}) {
  const meta = collectionMeta(collection);
  const [kind, setKind] = useState<ProofKind>("figure");
  const [text, setText] = useState(() =>
    JSON.stringify(templateFor(collection, "figure"), null, 2),
  );
  const [localError, setLocalError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [state, formAction] = useActionState(action, IDLE_ACTION_STATE);
  const categoryValue = meta.categoryField
    ? (() => {
        try {
          const parsed = JSON.parse(text) as Record<string, unknown>;
          return typeof parsed[meta.categoryField] === "string"
            ? (parsed[meta.categoryField] as string)
            : "";
        } catch {
          return "";
        }
      })()
    : "";

  const needsSlug =
    collection === "services" ||
    collection === "service-categories" ||
    collection === "projects" ||
    collection === "products";

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    const checked = validatePayloadText(text, collection, {
      kind: meta.identityKind ? kind : null,
    });

    if (!checked.ok) {
      event.preventDefault();
      setLocalError(checked.message);
      textareaRef.current?.focus();
      return;
    }

    const form = event.currentTarget;
    const slug = form.elements.namedItem("slug");

    if (needsSlug && slug instanceof HTMLInputElement && !slug.value.trim()) {
      event.preventDefault();
      setLocalError("Enter a slug before creating the item.");
      slug.focus();
    }
  }

  function handleFormat() {
    const formatted = formatPayloadText(text, collection);

    if (!formatted.ok) {
      setLocalError(formatted.message);
      setNotice(null);
      return;
    }

    setText(formatted.text);
    setLocalError(null);
    setNotice("JSON formatted. Server-side validation still applies.");
  }

  function handleKindChange(next: ProofKind) {
    setKind(next);
    const template = templateFor(collection, next);
    const payload =
      template && typeof template === "object"
        ? (template as Record<string, unknown>).payload
        : undefined;
    const updated = updatePayloadField(
      text,
      collection,
      "payload",
      payload,
    );

    if (updated.ok) {
      setText(updated.text);
      setLocalError(null);
    }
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

  return (
    <details className="rounded-xl border border-border bg-card p-4">
      <summary className="cursor-pointer text-sm font-semibold">
        Create {meta.label.toLowerCase()} item
      </summary>
      <div className="mt-4 space-y-4">
        <p className="text-sm text-muted">
          This creates the identity and version 1 draft. Fill the template, then
          continue in the editor.
        </p>

        <form action={formAction} onSubmit={handleSubmit} className="space-y-4">
          {needsSlug ? (
            <div className="space-y-1.5">
              <label htmlFor="create-slug" className="block text-sm font-medium">
                Slug
              </label>
              <input
                id="create-slug"
                name="slug"
                type="text"
                required
                maxLength={160}
                pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
                placeholder="example-service"
                className={INPUT_CLASS}
              />
              <p className="text-xs text-muted">
                Lowercase, hyphenated, immutable in Phase 1.
              </p>
            </div>
          ) : null}

          {meta.identityKind ? (
            <div className="space-y-1.5">
              <label htmlFor="create-kind" className="block text-sm font-medium">
                Proof kind
              </label>
              <select
                id="create-kind"
                name="kind"
                value={kind}
                onChange={(event) =>
                  handleKindChange(event.target.value as ProofKind)
                }
                className={INPUT_CLASS}
              >
                {PROOF_KINDS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {meta.categoryField ? (
            <div className="space-y-1.5">
              <label
                htmlFor="create-category"
                className="block text-sm font-medium"
              >
                Service category
              </label>
              <select
                id="create-category"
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
            </div>
          ) : null}

          <div className="space-y-1.5">
            <label htmlFor="create-payload" className="block text-sm font-medium">
              Initial JSON payload
            </label>
            <textarea
              id="create-payload"
              ref={textareaRef}
              name="payload"
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                setLocalError(null);
                setNotice(null);
              }}
              spellCheck={false}
              required
              className={TEXTAREA_CLASS}
            />
            {localError ? (
              <p role="alert" className="text-sm text-red-700 dark:text-red-300">
                {localError}
              </p>
            ) : null}
            {notice ? (
              <p role="status" className="text-sm text-muted">
                {notice}
              </p>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <SubmitButton pendingLabel="Creating…">Create item</SubmitButton>
            <button
              type="button"
              onClick={handleFormat}
              className="inline-flex min-h-11 items-center rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-background focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              Format JSON
            </button>
          </div>

          <AdminActionFeedback state={state} />
        </form>
      </div>
    </details>
  );
}
