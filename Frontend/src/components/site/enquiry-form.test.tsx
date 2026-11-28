// @vitest-environment jsdom

import { describe, expect, it, vi } from "vitest";

vi.mock("./turnstile", () => ({
  Turnstile: () => (
    <input type="hidden" name="turnstile_token" defaultValue="test-token" />
  ),
}));

import { EnquiryFormView } from "@/components/site/enquiry-form";
import {
  INITIAL_ENQUIRY_STATE,
  type EnquiryState,
} from "@/lib/site/enquiry-state";
import {
  TEST_PRIVACY_NOTICE,
  TEST_SERVICE_GROUP,
} from "@/test/site";
import { render, screen } from "@/test/react";

const formAction = vi.fn<(formData: FormData) => void>();

function renderForm(state: EnquiryState = INITIAL_ENQUIRY_STATE) {
  return render(
    <EnquiryFormView
      state={state}
      formAction={formAction}
      privacyNotice={TEST_PRIVACY_NOTICE}
      services={[TEST_SERVICE_GROUP]}
      contactEmail="hello@example.test"
      turnstileSiteKey="test-site-key"
      sourcePage="/#contact"
    />,
  );
}

describe("enquiry form", () => {
  it("renders labelled required fields, the consent version and no marketing opt-in", () => {
    renderForm();

    expect(screen.getByLabelText("Name")).toBeRequired();
    expect(screen.getByLabelText("Email address")).toBeRequired();
    expect(screen.getByLabelText("Company (optional)")).not.toBeRequired();
    expect(screen.getByLabelText("Service (optional)")).toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toBeRequired();
    expect(
      screen.getByLabelText(
        "I agree to the privacy notice (Version 1).",
      ),
    ).toBeRequired();
    expect(
      document.querySelector(
        'input[name="consent_notice_version_id"]',
      ),
    ).toHaveValue(TEST_PRIVACY_NOTICE.version_id);
    expect(
      screen.getByRole("option", { name: "Example service" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("option", { name: "Not sure" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("checkbox", { name: /marketing|newsletter/i }),
    ).toBeNull();
    expect(
      screen.queryByText("There is a problem"),
    ).toBeNull();
  });

  it("announces 422 field errors, links them and keeps submitted values", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "validation",
      message: "Check the highlighted fields and try again.",
      values: {
        name: "Alex Example",
        email: "alex@example.test",
        company: "Example Ltd",
        serviceId: "",
        message: "Example message.",
      },
      fieldErrors: {
        name: "Enter your name.",
        email: "Enter a valid email address.",
      },
    });

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("There is a problem");
    expect(alert).toHaveFocus();
    expect(
      screen.getByRole("link", { name: /Name: Enter your name\./ }),
    ).toHaveAttribute("href", "#enquiry-name");
    expect(screen.getByLabelText("Name")).toHaveValue("Alex Example");
    expect(screen.getByLabelText("Name")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(screen.getByLabelText("Email address")).toHaveValue(
      "alex@example.test",
    );
    expect(screen.getByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
  });

  it("reports a 429 retry wait without a contact fallback", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "rate_limited",
      message: "Too many enquiries have been sent. Try again in 2 minutes.",
      retryAfterSeconds: 120,
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Try again in 2 minutes",
    );
    expect(
      screen.queryByRole("link", { name: "hello@example.test" }),
    ).toBeNull();
  });

  it("shows the backend fallback email for a 503", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "service",
      message: "The enquiry could not be sent because a service is unavailable.",
      fallbackEmail: "fallback@example.test",
    });

    expect(
      screen.getByRole("link", { name: "fallback@example.test" }),
    ).toHaveAttribute("href", "mailto:fallback@example.test");
  });

  it("uses the site contact email for a service failure without one", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "service",
      message: "The enquiry could not be sent.",
    });

    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
  });

  it("refreshes the consent version after a privacy notice change", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "privacy",
      message: "The privacy notice has been updated.",
      privacyNoticeChanged: true,
      consentVersionId: "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
    });

    expect(
      document.querySelector(
        'input[name="consent_notice_version_id"]',
      ),
    ).toHaveValue("1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d");
    expect(
      screen.getByRole("link", { name: "Read the updated privacy notice" }),
    ).toHaveAttribute("href", "/privacy");
  });

  it("stops the form when the privacy notice is unavailable", () => {
    renderForm({
      status: "error",
      attempt: 1,
      kind: "privacy",
      message:
        "The privacy notice is not available, so this form cannot send enquiries.",
      privacyUnavailable: true,
    });

    expect(
      screen.getByRole("heading", { name: "Enquiry form unavailable" }),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Name")).toBeNull();
    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
  });

  it("replaces the form with a neutral success message after 201", () => {
    renderForm({
      status: "success",
      attempt: 1,
      message: "Thank you. Your enquiry has been received.",
    });

    expect(screen.getByRole("status")).toHaveTextContent("Enquiry received");
    expect(screen.queryByLabelText("Name")).toBeNull();
  });

  it("renders an unavailable state when the site has no privacy notice", () => {
    render(
      <EnquiryFormView
        state={INITIAL_ENQUIRY_STATE}
        formAction={formAction}
        privacyNotice={null}
        services={[]}
        contactEmail="hello@example.test"
        turnstileSiteKey="test-site-key"
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Enquiry form unavailable" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
