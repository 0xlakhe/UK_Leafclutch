"use client";

import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";

import { SubmitButton } from "@/components/submit-button";
import type { components } from "@/lib/api/schema";
import {
  ENQUIRY_FIELD_IDS,
  ENQUIRY_FIELD_LABELS,
  ENQUIRY_LIMITS,
  DEFAULT_SOURCE_PAGE,
  type EnquiryField,
  type EnquiryFieldErrors,
  type EnquiryState,
} from "@/lib/site/enquiry-state";
import { Turnstile } from "./turnstile";

type PrivacyNoticeRef = components["schemas"]["PrivacyNoticeRef"];
type ServiceGroup = components["schemas"]["ServiceGroup"];

export type EnquiryFormViewProps = {
  state: EnquiryState;
  formAction: (formData: FormData) => void;
  privacyNotice: PrivacyNoticeRef | null;
  services: ServiceGroup[];
  contactEmail: string;
  turnstileSiteKey: string;
  sourcePage?: string;
};

const INPUT_CLASS =
  "block min-h-11 w-full rounded-md border border-border bg-background px-3 py-2 text-base focus-visible:outline-2 focus-visible:outline-offset-2 sm:text-sm";

function errorId(id: string): string {
  return `${id}-error`;
}

function describedBy(
  id: string,
  options: { hint?: boolean; error?: string },
): string | undefined {
  const ids = [
    options.hint ? `${id}-hint` : null,
    options.error ? errorId(id) : null,
  ].filter((value): value is string => Boolean(value));

  return ids.length > 0 ? ids.join(" ") : undefined;
}

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) {
    return null;
  }

  return (
    <p id={errorId(id)} className="text-sm text-red-700 dark:text-red-300">
      {message}
    </p>
  );
}

function FieldShell({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
      <FieldError id={id} message={error} />
    </div>
  );
}

function PrivacyUnavailable({
  contactEmail,
  message,
}: {
  contactEmail: string;
  message: string;
}) {
  return (
    <div
      role="alert"
      className="space-y-3 rounded-xl border border-border bg-card p-6"
    >
      <h3 className="text-lg font-semibold">Enquiry form unavailable</h3>
      <p className="text-sm">{message}</p>
      <p className="text-sm">
        You can email{" "}
        <a
          href={`mailto:${contactEmail}`}
          className="break-all font-medium underline underline-offset-4"
        >
          {contactEmail}
        </a>{" "}
        instead.
      </p>
    </div>
  );
}

function ErrorSummary({
  state,
  contactEmail,
  summaryRef,
}: {
  state: EnquiryState;
  contactEmail: string;
  summaryRef: React.RefObject<HTMLDivElement | null>;
}) {
  const errors = state.fieldErrors ?? {};
  const entries = (Object.entries(errors) as [EnquiryField, string][]).filter(
    ([field, message]) =>
      Boolean(message) &&
      Boolean(ENQUIRY_FIELD_LABELS[field]) &&
      Boolean(ENQUIRY_FIELD_IDS[field]),
  );
  const fallbackEmail = state.fallbackEmail ?? contactEmail;
  const showFallback =
    state.kind === "service" ||
    state.kind === "privacy" ||
    state.kind === "configuration";

  return (
    <div
      ref={summaryRef}
      tabIndex={-1}
      role="alert"
      aria-labelledby="enquiry-error-heading"
      className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-950 focus-visible:outline-2 focus-visible:outline-offset-2 dark:border-red-900 dark:bg-red-950 dark:text-red-100"
    >
      <h4 id="enquiry-error-heading" className="font-semibold">
        There is a problem
      </h4>
      {state.message ? <p className="mt-2">{state.message}</p> : null}
      {entries.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {entries.map(([field, message]) => {
            const id = ENQUIRY_FIELD_IDS[field];

            return (
              <li key={field}>
                <a
                  href={id ? `#${id}` : "#enquiry-form"}
                  className="underline underline-offset-4"
                >
                  {ENQUIRY_FIELD_LABELS[field]}: {message}
                </a>
              </li>
            );
          })}
        </ul>
      ) : null}
      {state.privacyNoticeChanged ? (
        <p className="mt-2">
          <Link href="/privacy" className="underline underline-offset-4">
            Read the updated privacy notice
          </Link>
        </p>
      ) : null}
      {showFallback ? (
        <p className="mt-2">
          You can email{" "}
          <a
            href={`mailto:${fallbackEmail}`}
            className="break-all underline underline-offset-4"
          >
            {fallbackEmail}
          </a>{" "}
          instead.
        </p>
      ) : null}
    </div>
  );
}

export function EnquiryFormView({
  state,
  formAction,
  privacyNotice,
  services,
  contactEmail,
  turnstileSiteKey,
  sourcePage = DEFAULT_SOURCE_PAGE,
}: EnquiryFormViewProps) {
  const summaryRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (state.status === "error") {
      summaryRef.current?.focus();
    }
  }, [state.status, state.attempt]);

  if (state.status === "success") {
    return (
      <div
        role="status"
        className="space-y-3 rounded-xl border border-emerald-300 bg-emerald-50 p-6 text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
      >
        <h3 className="text-lg font-semibold">Enquiry received</h3>
        <p className="text-sm">{state.message}</p>
      </div>
    );
  }

  if (!privacyNotice) {
    return (
      <PrivacyUnavailable
        contactEmail={contactEmail}
        message="The privacy notice has not been published, so the form cannot accept enquiries."
      />
    );
  }

  if (state.privacyUnavailable) {
    return (
      <PrivacyUnavailable
        contactEmail={state.fallbackEmail ?? contactEmail}
        message={
          state.message ??
          "The privacy notice is not available, so the form cannot accept enquiries."
        }
      />
    );
  }

  const errors: EnquiryFieldErrors = state.fieldErrors ?? {};
  const values = state.values;
  const versionId = state.consentVersionId ?? privacyNotice.version_id;
  const selectableGroups = services.filter((group) => group.items.length > 0);

  return (
    <div id="enquiry-form" className="space-y-5">
      <h3 className="text-lg font-semibold">Send an enquiry</h3>

      {state.status === "error" ? (
        <ErrorSummary
          state={state}
          contactEmail={contactEmail}
          summaryRef={summaryRef}
        />
      ) : null}

      <form
        key={state.attempt}
        action={formAction}
        className="relative space-y-5"
      >
        <input type="hidden" name="source_page" value={sourcePage} />
        <input type="hidden" name="consent_notice_version_id" value={versionId} />

        <div
          aria-hidden="true"
          className="pointer-events-none absolute -left-[10000px] top-auto h-px w-px overflow-hidden"
        >
          <label htmlFor="enquiry-website">Website</label>
          <input
            id="enquiry-website"
            name="website"
            type="text"
            tabIndex={-1}
            autoComplete="off"
          />
        </div>

        <FieldShell
          id={ENQUIRY_FIELD_IDS.name ?? "enquiry-name"}
          label="Name"
          error={errors.name}
        >
          <input
            id={ENQUIRY_FIELD_IDS.name ?? "enquiry-name"}
            name="name"
            type="text"
            autoComplete="name"
            required
            maxLength={ENQUIRY_LIMITS.name}
            defaultValue={values?.name ?? ""}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={describedBy(
              ENQUIRY_FIELD_IDS.name ?? "enquiry-name",
              { error: errors.name },
            )}
            className={INPUT_CLASS}
          />
        </FieldShell>

        <FieldShell
          id={ENQUIRY_FIELD_IDS.email ?? "enquiry-email"}
          label="Email address"
          hint="We use this only to reply to your enquiry."
          error={errors.email}
        >
          <input
            id={ENQUIRY_FIELD_IDS.email ?? "enquiry-email"}
            name="email"
            type="email"
            inputMode="email"
            autoComplete="email"
            required
            maxLength={ENQUIRY_LIMITS.email}
            defaultValue={values?.email ?? ""}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={describedBy(
              ENQUIRY_FIELD_IDS.email ?? "enquiry-email",
              { hint: true, error: errors.email },
            )}
            className={INPUT_CLASS}
          />
        </FieldShell>

        <FieldShell
          id={ENQUIRY_FIELD_IDS.company ?? "enquiry-company"}
          label="Company (optional)"
          error={errors.company}
        >
          <input
            id={ENQUIRY_FIELD_IDS.company ?? "enquiry-company"}
            name="company"
            type="text"
            autoComplete="organization"
            maxLength={ENQUIRY_LIMITS.company}
            defaultValue={values?.company ?? ""}
            aria-invalid={errors.company ? true : undefined}
            aria-describedby={describedBy(
              ENQUIRY_FIELD_IDS.company ?? "enquiry-company",
              { error: errors.company },
            )}
            className={INPUT_CLASS}
          />
        </FieldShell>

        {selectableGroups.length > 0 ? (
          <FieldShell
            id={ENQUIRY_FIELD_IDS.service_id ?? "enquiry-service"}
            label="Service (optional)"
            error={errors.service_id}
          >
            <select
              id={ENQUIRY_FIELD_IDS.service_id ?? "enquiry-service"}
              name="service_id"
              defaultValue={values?.serviceId ?? ""}
              aria-invalid={errors.service_id ? true : undefined}
              aria-describedby={describedBy(
                ENQUIRY_FIELD_IDS.service_id ?? "enquiry-service",
                { error: errors.service_id },
              )}
              className={INPUT_CLASS}
            >
              <option value="">Not sure</option>
              {selectableGroups.map((group) => (
                <optgroup key={group.category.id} label={group.category.name}>
                  {group.items.map((service) => (
                    <option key={service.id} value={service.id}>
                      {service.title}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </FieldShell>
        ) : null}

        <FieldShell
          id={ENQUIRY_FIELD_IDS.message ?? "enquiry-message"}
          label="Message"
          hint="Tell us what you need help with. Do not include sensitive personal data."
          error={errors.message}
        >
          <textarea
            id={ENQUIRY_FIELD_IDS.message ?? "enquiry-message"}
            name="message"
            required
            rows={6}
            maxLength={ENQUIRY_LIMITS.message}
            defaultValue={values?.message ?? ""}
            aria-invalid={errors.message ? true : undefined}
            aria-describedby={describedBy(
              ENQUIRY_FIELD_IDS.message ?? "enquiry-message",
              { hint: true, error: errors.message },
            )}
            className={`${INPUT_CLASS} min-h-32`}
          />
        </FieldShell>

        <div className="space-y-1.5">
          <div className="flex min-h-11 items-start gap-3 py-2">
            <input
              id="enquiry-consent"
              name="consent"
              type="checkbox"
              value="on"
              required
              aria-invalid={errors.consent ? true : undefined}
              aria-describedby={describedBy("enquiry-consent", {
                hint: true,
                error: errors.consent,
              })}
              className="mt-1 size-5 shrink-0 rounded border-border"
            />
            <div className="text-sm leading-6">
              <label htmlFor="enquiry-consent">
                I agree to the privacy notice ({privacyNotice.version_label}).
              </label>
              <p id="enquiry-consent-hint" className="text-xs text-muted">
                <Link href="/privacy" className="underline underline-offset-4">
                  Read the privacy notice
                </Link>
              </p>
            </div>
          </div>
          <FieldError id="enquiry-consent" message={errors.consent} />
        </div>

        <div
          id="enquiry-turnstile"
          tabIndex={-1}
          className="space-y-1.5 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <p className="text-sm font-medium">Verification check</p>
          <Turnstile
            siteKey={turnstileSiteKey}
            contactEmail={contactEmail}
          />
          <FieldError id="enquiry-turnstile" message={errors.turnstile} />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SubmitButton
            pendingLabel="Sending enquiry…"
            disabled={!turnstileSiteKey}
          >
            Send enquiry
          </SubmitButton>
          <p className="text-xs text-muted">
            Required fields: name, email, message and consent.
          </p>
        </div>
      </form>
    </div>
  );
}
