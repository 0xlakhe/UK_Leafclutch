// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("@/components/site/enquiry-form-container", () => ({
  EnquiryForm: ({ privacyNotice }: { privacyNotice: unknown }) => (
    <div data-testid="enquiry-form">
      {privacyNotice ? "form-ready" : "form-unavailable"}
    </div>
  ),
}));

import { LandingView } from "@/components/site/landing-view";
import {
  TEST_FAQ,
  TEST_FIGURE,
  TEST_LOGO,
  TEST_PRIVACY_NOTICE,
  TEST_PROJECT,
  TEST_SERVICE_GROUP,
  TEST_SITE,
  TEST_TESTIMONIAL,
  contactSection,
  faqsSection,
  featuredWorkSection,
  heroSection,
  proofSection,
  servicesSection,
  testLanding,
  testimonialsSection,
} from "@/test/site";
import { render, screen } from "@/test/react";

function renderLanding(landing = testLanding()) {
  return render(
    <LandingView
      site={TEST_SITE}
      landing={landing}
      turnstileSiteKey="test-site-key"
    />,
  );
}

function sectionIds(): string[] {
  return Array.from(document.querySelectorAll("main > section")).map(
    (section) => section.id,
  );
}

describe("landing page", () => {
  it("renders published sections in the fixed order regardless of payload order", () => {
    renderLanding(
      testLanding({
        sections: [
          contactSection(9),
          faqsSection(8),
          heroSection(0),
          servicesSection(2),
        ],
        services: [TEST_SERVICE_GROUP],
        faqs: [TEST_FAQ],
      }),
    );

    expect(sectionIds()).toEqual(["hero", "services", "faqs", "contact"]);
    expect(
      screen.getByRole("heading", { level: 1, name: "Example headline" }),
    ).toBeInTheDocument();
  });

  it("omits groups that have no published content", () => {
    renderLanding(
      testLanding({
        sections: [
          heroSection(0),
          proofSection(1),
          servicesSection(2),
          featuredWorkSection(4),
          testimonialsSection(7),
          faqsSection(8),
          contactSection(9),
        ],
      }),
    );

    expect(sectionIds()).toEqual(["hero", "contact"]);
    expect(screen.queryByRole("heading", { name: "Proof" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Services" })).toBeNull();
    expect(
      screen.queryByRole("heading", { name: "Featured work" }),
    ).toBeNull();
    expect(
      screen.queryByRole("heading", { name: "Testimonials" }),
    ).toBeNull();
    expect(screen.queryByRole("heading", { name: "FAQs" })).toBeNull();
  });

  it("renders figures, projects, testimonials, logos and FAQs from the payload", () => {
    renderLanding(
      testLanding({
        sections: [
          proofSection(1),
          featuredWorkSection(4),
          testimonialsSection(7),
          faqsSection(8),
        ],
        proof_figures: [TEST_FIGURE],
        featured_projects: [TEST_PROJECT],
        testimonials: [TEST_TESTIMONIAL],
        client_logos: [TEST_LOGO],
        faqs: [TEST_FAQ],
      }),
    );

    expect(screen.getByText("Example figure")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("Example project")).toBeInTheDocument();
    expect(screen.getByText("Example result.")).toBeInTheDocument();
    expect(screen.getByText(/Example testimonial\./)).toBeInTheDocument();
    expect(screen.getByText("Alex Example, Director, Example Org")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Example Org logo" })).toBeInTheDocument();
    expect(screen.getByText("Example question?")).toBeInTheDocument();
    expect(screen.getByText("Example answer.")).toBeInTheDocument();
  });

  it("adds a contact section with the enquiry form when none is published", () => {
    renderLanding(testLanding({ sections: [heroSection(0)] }));

    expect(screen.getByRole("heading", { name: "Contact" })).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
    expect(screen.getByTestId("enquiry-form")).toHaveTextContent("form-ready");
  });

  it("falls back to the published legal name when the hero is absent", () => {
    renderLanding(testLanding({ sections: [contactSection(9)] }));

    expect(
      screen.getByRole("heading", { level: 1, name: "Example Trading Ltd" }),
    ).toBeInTheDocument();
  });

  it("renders the enquiry form as unavailable when no privacy notice is published", () => {
    render(
      <LandingView
        site={{ ...TEST_SITE, privacy_notice: null }}
        landing={testLanding({ sections: [contactSection(9)] })}
        turnstileSiteKey=""
      />,
    );

    expect(screen.getByTestId("enquiry-form")).toHaveTextContent(
      "form-unavailable",
    );
  });

  it("drops duplicate and unknown section keys", () => {
    renderLanding(
      testLanding({
        sections: [
          heroSection(0),
          heroSection(1),
          {
            key: "contact",
            position: 3,
            payload: {
              section_key: "about",
              heading: "About",
              body: "About text.",
              media_id: null,
            },
          },
        ],
      }),
    );

    expect(sectionIds()).toEqual(["hero", "about", "contact"]);
    expect(
      screen.getByRole("heading", { level: 1, name: "Example headline" }),
    ).toBeInTheDocument();
  });

  it("does not render a privacy version when the site has no notice", () => {
    render(
      <LandingView
        site={{ ...TEST_SITE, privacy_notice: null }}
        landing={testLanding({ sections: [contactSection(9)] })}
        turnstileSiteKey="test-site-key"
      />,
    );

    expect(screen.getByTestId("enquiry-form")).toHaveTextContent(
      "form-unavailable",
    );
    expect(screen.queryByText(TEST_PRIVACY_NOTICE.version_label)).toBeNull();
  });
});
