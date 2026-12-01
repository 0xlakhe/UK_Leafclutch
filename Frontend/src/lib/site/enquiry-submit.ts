import "server-only";

import type { ApiClient } from "@/lib/api/client";
import type { ApiFieldErrors } from "@/lib/api/errors";
import type { EnquiryRequestHeaders } from "@/lib/api/services/public-enquiries";
import { createEnquiry } from "@/lib/api/services";
import { assertSameOrigin } from "@/lib/auth/csrf";

import {
  DEFAULT_SOURCE_PAGE,
  ENQUIRY_LIMITS,
  type EnquiryField,
  type EnquiryFieldErrors,
  type EnquiryState,
  type EnquiryValues,
} from "./enquiry-state";
import { formatWait } from "./format";

export type EnquiryRequestContext = {
  client: ApiClient;
  headers: EnquiryRequestHeaders;
  origin: string | null;
  referer: string | null;
  appUrl: string;
};

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const CONTROL_CHARACTERS = /[\u0000-\u001f\u007f]/;

const BACKEND_FIELD_MAP: Readonly<Record<string, EnquiryField>> = {
  name: "name",
  email: "email",
  company: "company",
  service_id: "service_id",
  message: "message",
  consent: "consent",
  consent_notice_version_id: "privacy",
  turnstile_token: "turnstile",
};

function text(formData: FormData, name: string): string {
  const value = formData.get(name);
  return typeof value === "string" ? value.trim() : "";
}

function readValues(formData: FormData): EnquiryValues {
  return {
    name: text(formData, "name"),
    email: text(formData, "email"),
    company: text(formData, "company"),
    serviceId: text(formData, "service_id"),
    message: text(formData, "message"),
  };
}

function readConsent(formData: FormData): boolean {
  const value = formData.get("consent");
  return value === "on" || value === "true" || value === "1";
}

function readSourcePage(formData: FormData): string {
  const value = text(formData, "source_page");

  if (
    !value ||
    value.length > ENQUIRY_LIMITS.sourcePage ||
    !value.startsWith("/") ||
    value.startsWith("//")
  ) {
    return DEFAULT_SOURCE_PAGE;
  }

  return value;
}

function mapFieldErrors(fields: ApiFieldErrors | undefined): EnquiryFieldErrors {
  const mapped: EnquiryFieldErrors = {};

  if (!fields) {
    return mapped;
  }

  for (const [key, message] of Object.entries(fields)) {
    const field = BACKEND_FIELD_MAP[key];

    if (field && message) {
      mapped[field] = message;
    }
  }

  return mapped;
}

function readFallbackEmail(value: unknown): string | undefined {
  if (typeof value !== "string") {
    return undefined;
  }

  const email = value.trim();

  if (email.length > ENQUIRY_LIMITS.email || !EMAIL_PATTERN.test(email)) {
    return undefined;
  }

  return email;
}

function failure(
  attempt: number,
  values: EnquiryValues,
  details: Omit<EnquiryState, "status" | "attempt" | "values">,
): EnquiryState {
  return {
    status: "error",
    attempt,
    values,
    ...details,
  };
}

function success(attempt: number): EnquiryState {
  return {
    status: "success",
    attempt,
    message:
      "Thank you. Your enquiry has been received and we will be in touch.",
  };
}

/**
 * Validates and submits the public enquiry form through the typed public
 * service. It returns a serialisable state; the browser never calls FastAPI.
 */
export async function submitEnquiry(
  previous: EnquiryState,
  formData: FormData,
  context: EnquiryRequestContext,
): Promise<EnquiryState> {
  const attempt = (previous.attempt ?? 0) + 1;

  try {
    assertSameOrigin(
      { origin: context.origin, referer: context.referer },
      context.appUrl,
    );
  } catch {
    return {
      status: "error",
      attempt,
      kind: "configuration",
      message:
        "This form could not be verified. Reload the page and try again.",
    };
  }

  const values = readValues(formData);

  // A filled honeypot gets the same response as a real submission without
  // reaching the API. The trap is never revealed.
  if (text(formData, "website") || text(formData, "honeypot")) {
    return success(attempt);
  }

  const consent = readConsent(formData);
  const consentVersionId = text(formData, "consent_notice_version_id");
  const turnstileToken = text(formData, "turnstile_token");
  const fieldErrors: EnquiryFieldErrors = {};

  if (!values.name) {
    fieldErrors.name = "Enter your name.";
  } else if (values.name.length > ENQUIRY_LIMITS.name) {
    fieldErrors.name = `Enter a name of ${ENQUIRY_LIMITS.name} characters or fewer.`;
  } else if (CONTROL_CHARACTERS.test(values.name)) {
    fieldErrors.name = "Enter a name without line breaks or tabs.";
  }

  if (!values.email) {
    fieldErrors.email = "Enter your email address.";
  } else if (
    values.email.length > ENQUIRY_LIMITS.email ||
    !EMAIL_PATTERN.test(values.email)
  ) {
    fieldErrors.email = "Enter a valid email address.";
  }

  if (values.company.length > ENQUIRY_LIMITS.company) {
    fieldErrors.company = `Enter a company name of ${ENQUIRY_LIMITS.company} characters or fewer.`;
  }

  if (!values.message) {
    fieldErrors.message = "Enter your message.";
  } else if (values.message.length > ENQUIRY_LIMITS.message) {
    fieldErrors.message = `Enter a message of ${ENQUIRY_LIMITS.message} characters or fewer.`;
  }

  if (!consent) {
    fieldErrors.consent = "Agree to the privacy notice before sending.";
  }

  if (!consentVersionId) {
    fieldErrors.privacy =
      "The privacy notice is not available. Reload the page and try again.";
  }

  if (!turnstileToken) {
    fieldErrors.turnstile = "Complete the verification check.";
  }

  if (Object.keys(fieldErrors).length > 0) {
    return failure(attempt, values, {
      kind: consentVersionId ? "validation" : "privacy",
      message: consentVersionId
        ? "Check the highlighted fields and try again."
        : "The privacy notice is not available, so this form cannot send enquiries.",
      fieldErrors,
      privacyUnavailable: !consentVersionId,
    });
  }

  const result = await createEnquiry(
    context.client,
    {
      name: values.name,
      email: values.email,
      company: values.company || null,
      service_id: values.serviceId || null,
      message: values.message,
      consent: true,
      consent_notice_version_id: consentVersionId,
      source_page: readSourcePage(formData),
      honeypot: "",
      turnstile_token: turnstileToken,
    },
    context.headers,
  );

  if (result.ok) {
    return success(attempt);
  }

  const error = result.error;
  const status = result.status;

  if (status === 422) {
    const mapped = mapFieldErrors(error.fields);

    return failure(attempt, values, {
      kind: "validation",
      message: "Check the highlighted fields and try again.",
      fieldErrors: mapped,
    });
  }

  if (status === 429 || error.code === "rate_limited") {
    const wait = formatWait(error.retryAfterSeconds);

    return failure(attempt, values, {
      kind: "rate_limited",
      message: wait
        ? `Too many enquiries have been sent. Try again in ${wait}.`
        : "Too many enquiries have been sent. Try again later.",
      retryAfterSeconds: error.retryAfterSeconds,
    });
  }

  if (status === 409 && error.code === "privacy_unavailable") {
    return failure(attempt, values, {
      kind: "privacy",
      message:
        "The privacy notice is not available, so this form cannot send enquiries.",
      privacyUnavailable: true,
    });
  }

  if (status === 409 && error.code === "privacy_notice_changed") {
    const currentVersionId = error.details?.current_version_id;

    return failure(attempt, values, {
      kind: "privacy",
      message:
        "The privacy notice has been updated. Read the current notice, tick the consent box again and resubmit.",
      privacyNoticeChanged: true,
      consentVersionId:
        typeof currentVersionId === "string" ? currentVersionId : undefined,
    });
  }

  if (error.code === "turnstile_failed") {
    return failure(attempt, values, {
      kind: "verification",
      message:
        "The verification check failed or expired. Complete it again and submit.",
      fieldErrors: {
        turnstile: "Complete the verification check again.",
      },
    });
  }

  if (
    error.isNetworkError ||
    status === null ||
    (status !== null && status >= 500)
  ) {
    return failure(attempt, values, {
      kind: "service",
      message:
        "The enquiry could not be sent because a service is unavailable. Try again shortly.",
      fallbackEmail: readFallbackEmail(error.details?.fallback_email),
    });
  }

  return failure(attempt, values, {
    kind: "service",
    message: "The enquiry could not be sent. Try again shortly.",
  });
}
