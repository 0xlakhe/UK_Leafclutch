import type { components } from "@/lib/api/schema";
import type { Landing, LegalPage, SiteSettings } from "@/lib/site/content";

type PageSection = components["schemas"]["PageSection"];

export const TEST_PRIVACY_NOTICE = {
  version_id: "7c1f6b1e-3f0e-4a4f-9a5c-2d8e6b7c0a11",
  version_label: "Version 1",
  title: "Privacy notice",
  path: "/privacy",
};

export const TEST_SITE: SiteSettings = {
  legal_name: "Example Trading Ltd",
  country_of_incorporation: "England and Wales",
  geographic_address: "1 Example Street\nLondon\nSW1A 1AA",
  contact_email: "hello@example.test",
  phone: "+44 20 0000 0000",
  working_hours: [
    { day: "Monday", closed: false, opens: "09:00", closes: "17:00" },
    { day: "Sunday", closed: true, opens: null, closes: null },
  ],
  footer_links: [{ label: "Example link", href: "/privacy" }],
  legal_pages: [
    { key: "privacy", slug: "privacy", title: "Privacy notice", path: "/privacy" },
    { key: "cookies", slug: "cookies", title: "Cookie notice", path: "/cookies" },
    { key: "terms", slug: "terms", title: "Terms", path: "/terms" },
    {
      key: "accessibility",
      slug: "accessibility",
      title: "Accessibility",
      path: "/accessibility",
    },
  ],
  privacy_notice: TEST_PRIVACY_NOTICE,
  seo_defaults: {
    meta_title: "Example title",
    meta_description: "Example description",
  },
};

export function heroSection(position = 0): PageSection {
  return {
    key: "hero",
    position,
    payload: {
      section_key: "hero",
      headline: "Example headline",
      introduction: "Example introduction.",
      primary_action: { label: "Contact us", href: "/#contact" },
      secondary_action: null,
      media_id: null,
    },
  };
}

export function proofSection(position = 1): PageSection {
  return {
    key: "proof_figures",
    position,
    payload: { section_key: "proof_figures", heading: "Proof" },
  };
}

export function servicesSection(position = 2): PageSection {
  return {
    key: "services",
    position,
    payload: {
      section_key: "services",
      heading: "Services",
      introduction: null,
    },
  };
}

export function notSureSection(position = 3): PageSection {
  return {
    key: "not_sure",
    position,
    payload: {
      section_key: "not_sure",
      heading: "Not sure where to start?",
      body: "Send us a message and we will help.",
      action: null,
    },
  };
}

export function featuredWorkSection(position = 4): PageSection {
  return {
    key: "featured_work",
    position,
    payload: {
      section_key: "featured_work",
      heading: "Featured work",
      introduction: null,
    },
  };
}

export function howWeWorkSection(position = 5): PageSection {
  return {
    key: "how_we_work",
    position,
    payload: {
      section_key: "how_we_work",
      heading: "How we work",
      introduction: null,
      stages: [
        { title: "Discover", body: "We start by understanding the need." },
      ],
      code_ownership_note: "You keep ownership of the code.",
      security_note: null,
      uk_hours_note: null,
    },
  };
}

export function aboutSection(position = 6): PageSection {
  return {
    key: "about",
    position,
    payload: {
      section_key: "about",
      heading: "About",
      body: "Example about text.",
      media_id: null,
    },
  };
}

export function testimonialsSection(position = 7): PageSection {
  return {
    key: "testimonials",
    position,
    payload: {
      section_key: "testimonials",
      heading: "Testimonials",
      introduction: null,
    },
  };
}

export function faqsSection(position = 8): PageSection {
  return {
    key: "faqs",
    position,
    payload: { section_key: "faqs", heading: "FAQs", introduction: null },
  };
}

export function contactSection(position = 9): PageSection {
  return {
    key: "contact",
    position,
    payload: {
      section_key: "contact",
      heading: "Contact",
      introduction: "Send an enquiry.",
      response_time_text: null,
      what_happens_next: null,
      calendar_link: null,
    },
  };
}

export function testLanding(overrides: Partial<Landing> = {}): Landing {
  return {
    seo: {},
    sections: [],
    services: [],
    featured_projects: [],
    proof_figures: [],
    testimonials: [],
    client_logos: [],
    faqs: [],
    ...overrides,
  };
}

export function testLegalPage(overrides: Partial<LegalPage> = {}): LegalPage {
  return {
    key: "privacy",
    slug: "privacy",
    title: "Privacy notice",
    body: "## How we use your data\n\nWe use enquiries to reply to you.",
    version_number: 1,
    effective_on: "2026-01-01",
    ...overrides,
  };
}

export const TEST_SERVICE_GROUP: components["schemas"]["ServiceGroup"] = {
  category: {
    id: "3f5a7c9e-1b2d-4f6a-8c0e-5a7b9d1f3e55",
    slug: "example-category",
    name: "Example category",
    description: "Example category description.",
  },
  items: [
    {
      id: "9f2a6c3d-1b4e-4d7a-8c5f-0e3b6a9d2c44",
      slug: "example-service",
      title: "Example service",
      short_description: "Example service description.",
      icon: null,
    },
  ],
};

export const TEST_PROJECT: components["schemas"]["ProjectPublic"] = {
  id: "4d6b8e0f-2a3c-4e5f-9b7d-1c3e5a7b9d22",
  slug: "example-project",
  title: "Example project",
  client_need: "Example client need.",
  work_done: "Example work done.",
  result: "Example result.",
  technologies: ["TypeScript", "PostgreSQL"],
  category: TEST_SERVICE_GROUP.category,
  media: [],
};

export const TEST_FIGURE: components["schemas"]["ProofFigure"] = {
  id: "5e7c9a1b-3d4f-5a6b-0c8e-2d4f6a8b0c33",
  value: "12",
  label: "Example figure",
  context: "Example context.",
};

export const TEST_TESTIMONIAL: components["schemas"]["Testimonial"] = {
  id: "6f8d0b2c-4e5a-6b7c-1d9f-3e5a7b9c1d44",
  quote: "Example testimonial.",
  attribution_name: "Alex Example",
  attribution_role: "Director",
  attribution_organisation: "Example Org",
};

export const TEST_LOGO: components["schemas"]["ClientLogo"] = {
  id: "7a9e1c3d-5f6b-7c8d-2e0a-4f6b8c0d2e55",
  organisation_name: "Example Org",
  website_url: "https://example.test",
  media: {
    id: "8b0f2d4e-6a7c-8d9e-3f1b-5a7c9d1e3f66",
    url: "https://media.example.test/logo.png",
    alt: "Example Org logo",
    width: 200,
    height: 80,
  },
};

export const TEST_FAQ: components["schemas"]["FAQ"] = {
  id: "9c1a3e5f-7b8d-9e0a-4a2c-6b8d0e2f4a77",
  question: "Example question?",
  answer: "Example answer.",
};
