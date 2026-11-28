/** Shared by the enquiry server action and its client form. No server imports. */

export type EnquiryField =
  | "name"
  | "email"
  | "company"
  | "service_id"
  | "message"
  | "consent"
  | "privacy"
  | "turnstile";

export type EnquiryFieldErrors = Partial<Record<EnquiryField, string>>;

export type EnquiryValues = {
  name: string;
  email: string;
  company: string;
  serviceId: string;
  message: string;
};

export type EnquiryErrorKind =
  | "validation"
  | "verification"
  | "rate_limited"
  | "privacy"
  | "service"
  | "configuration";

export type EnquiryState = {
  status: "idle" | "success" | "error";
  /** Changes on every attempt so the form remounts with server-returned values. */
  attempt: number;
  message?: string;
  fieldErrors?: EnquiryFieldErrors;
  values?: EnquiryValues;
  kind?: EnquiryErrorKind;
  fallbackEmail?: string;
  consentVersionId?: string;
  privacyUnavailable?: boolean;
  privacyNoticeChanged?: boolean;
  retryAfterSeconds?: number;
};

export const ENQUIRY_LIMITS = {
  name: 200,
  email: 320,
  company: 200,
  message: 5_000,
  sourcePage: 500,
} as const;

export const DEFAULT_SOURCE_PAGE = "/#contact";

export const EMPTY_ENQUIRY_VALUES: EnquiryValues = {
  name: "",
  email: "",
  company: "",
  serviceId: "",
  message: "",
};

export const INITIAL_ENQUIRY_STATE: EnquiryState = {
  status: "idle",
  attempt: 0,
};

export const ENQUIRY_FIELD_LABELS: Partial<Record<EnquiryField, string>> = {
  name: "Name",
  email: "Email address",
  company: "Company",
  service_id: "Service",
  message: "Message",
  consent: "Privacy consent",
  privacy: "Privacy notice",
  turnstile: "Verification check",
};

export const ENQUIRY_FIELD_IDS: Partial<Record<EnquiryField, string>> = {
  name: "enquiry-name",
  email: "enquiry-email",
  company: "enquiry-company",
  service_id: "enquiry-service",
  message: "enquiry-message",
  consent: "enquiry-consent",
  privacy: "enquiry-consent",
  turnstile: "enquiry-turnstile",
};
