import type { components } from "@/lib/api/schema";
import type { Landing, SiteSettings } from "@/lib/site/content";

import { ActionLink } from "./action-link";
import { EnquiryForm } from "./enquiry-form-container";
import { SiteImage } from "./site-image";

type PageSection = components["schemas"]["PageSection"];
type HeroPayload = components["schemas"]["HeroSectionPayload"];
type ProofFiguresPayload = components["schemas"]["ProofFiguresSectionPayload"];
type ServicesPayload = components["schemas"]["ServicesSectionPayload"];
type NotSurePayload = components["schemas"]["NotSureSectionPayload"];
type FeaturedWorkPayload = components["schemas"]["FeaturedWorkSectionPayload"];
type HowWeWorkPayload = components["schemas"]["HowWeWorkSectionPayload"];
type AboutPayload = components["schemas"]["AboutSectionPayload"];
type TestimonialsPayload = components["schemas"]["TestimonialsSectionPayload"];
type FaqPayload = components["schemas"]["FAQSectionPayload"];
type ContactPayload = components["schemas"]["ContactSectionPayload"];

const SECTION_ORDER = [
  "hero",
  "proof_figures",
  "services",
  "not_sure",
  "featured_work",
  "how_we_work",
  "about",
  "testimonials",
  "faqs",
  "contact",
] as const;

type SectionKey = (typeof SECTION_ORDER)[number];

const SECTION_IDS: Record<SectionKey, string> = {
  hero: "hero",
  proof_figures: "proof",
  services: "services",
  not_sure: "not-sure",
  featured_work: "work",
  how_we_work: "how-we-work",
  about: "about",
  testimonials: "testimonials",
  faqs: "faqs",
  contact: "contact",
};

function isSectionKey(value: string): value is SectionKey {
  return (SECTION_ORDER as readonly string[]).includes(value);
}

/**
 * The API returns published sections in fixed order. This also de-duplicates
 * keys and drops anything the renderers do not know, so an unknown future
 * section cannot break the page.
 */
export function orderedSections(sections: PageSection[]): PageSection[] {
  const byKey = new Map<SectionKey, PageSection>();

  for (const section of [...sections].sort((a, b) => a.position - b.position)) {
    if (isSectionKey(section.key) && !byKey.has(section.key)) {
      byKey.set(section.key, section);
    }
  }

  return SECTION_ORDER.flatMap((key) => {
    const section = byKey.get(key);
    return section ? [section] : [];
  });
}

function sectionHasContent(section: PageSection, landing: Landing): boolean {
  switch (section.payload.section_key) {
    case "hero":
    case "not_sure":
    case "about":
    case "contact":
      return true;
    case "proof_figures":
      return landing.proof_figures.length > 0;
    case "services":
      return landing.services.some((group) => group.items.length > 0);
    case "featured_work":
      return landing.featured_projects.length > 0;
    case "how_we_work":
      return (
        (section.payload.stages?.length ?? 0) > 0 ||
        Boolean(
          section.payload.introduction ||
            section.payload.code_ownership_note ||
            section.payload.security_note ||
            section.payload.uk_hours_note,
        )
      );
    case "testimonials":
      return (
        landing.testimonials.length > 0 || landing.client_logos.length > 0
      );
    case "faqs":
      return landing.faqs.length > 0;
  }
}

function SectionHeading({
  id,
  fallback,
  children,
}: {
  id: string;
  fallback: string;
  children?: string | null;
}) {
  return (
    <h2
      id={id}
      className="max-w-3xl break-words text-2xl font-semibold tracking-tight sm:text-3xl"
    >
      {children?.trim() || fallback}
    </h2>
  );
}

function Introduction({ children }: { children?: string | null }) {
  if (!children?.trim()) {
    return null;
  }

  return (
    <p className="mt-4 max-w-2xl whitespace-pre-line text-base leading-7 text-muted sm:text-lg sm:leading-8">
      {children}
    </p>
  );
}

function Hero({ payload }: { payload: HeroPayload }) {
  return (
    <section
      id={SECTION_IDS.hero}
      aria-labelledby="hero-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6 sm:py-24 lg:px-8">
        <h1
          id="hero-heading"
          className="max-w-3xl break-words text-4xl font-semibold tracking-tight sm:text-5xl"
        >
          {payload.headline}
        </h1>
        <Introduction>{payload.introduction}</Introduction>
        {payload.primary_action || payload.secondary_action ? (
          <div className="mt-8 flex flex-wrap gap-3">
            {payload.primary_action ? (
              <ActionLink
                href={payload.primary_action.href}
                label={payload.primary_action.label}
                variant="primary"
              />
            ) : null}
            {payload.secondary_action ? (
              <ActionLink
                href={payload.secondary_action.href}
                label={payload.secondary_action.label}
                variant="secondary"
              />
            ) : null}
          </div>
        ) : null}
      </div>
    </section>
  );
}

function ProofFigures({
  payload,
  figures,
}: {
  payload: ProofFiguresPayload;
  figures: Landing["proof_figures"];
}) {
  return (
    <section
      id={SECTION_IDS.proof_figures}
      aria-labelledby="proof-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="proof-heading" fallback="Proof">
          {payload.heading}
        </SectionHeading>
        <dl className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {figures.map((figure) => (
            <div
              key={figure.id}
              className="min-w-0 rounded-xl border border-border bg-card p-5"
            >
              <dt className="text-sm text-muted">{figure.label}</dt>
              <dd className="mt-1 break-words text-3xl font-semibold tracking-tight">
                {figure.value}
              </dd>
              {figure.context ? (
                <dd className="mt-2 whitespace-pre-line text-sm text-muted">
                  {figure.context}
                </dd>
              ) : null}
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function Services({
  payload,
  groups,
}: {
  payload: ServicesPayload;
  groups: Landing["services"];
}) {
  const renderable = groups.filter((group) => group.items.length > 0);

  return (
    <section
      id={SECTION_IDS.services}
      aria-labelledby="services-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="services-heading" fallback="Services">
          {payload.heading}
        </SectionHeading>
        <Introduction>{payload.introduction}</Introduction>
        <div className="mt-8 grid gap-4 lg:grid-cols-2">
          {renderable.map((group) => (
            <div
              key={group.category.id}
              className="min-w-0 rounded-xl border border-border bg-card p-6"
            >
              <h3 className="break-words text-xl font-semibold">
                {group.category.name}
              </h3>
              {group.category.description ? (
                <p className="mt-2 whitespace-pre-line text-sm leading-6 text-muted">
                  {group.category.description}
                </p>
              ) : null}
              <ul className="mt-5 space-y-5">
                {group.items.map((service) => (
                  <li key={service.id} className="min-w-0">
                    {service.icon ? (
                      <SiteImage
                        media={service.icon}
                        fallbackAlt=""
                        className="mb-2 size-10 object-contain"
                      />
                    ) : null}
                    <h4 className="break-words font-semibold">{service.title}</h4>
                    <p className="mt-1 whitespace-pre-line text-sm leading-6 text-muted">
                      {service.short_description}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function NotSure({ payload }: { payload: NotSurePayload }) {
  return (
    <section
      id={SECTION_IDS.not_sure}
      aria-labelledby="not-sure-heading"
      className="border-b border-border bg-card/40"
    >
      <div className="mx-auto w-full max-w-4xl px-4 py-14 sm:px-6 lg:px-8">
        <h2
          id="not-sure-heading"
          className="break-words text-2xl font-semibold tracking-tight sm:text-3xl"
        >
          {payload.heading}
        </h2>
        <p className="mt-4 max-w-2xl whitespace-pre-line text-base leading-7 text-muted">
          {payload.body}
        </p>
        {payload.action ? (
          <div className="mt-6">
            <ActionLink
              href={payload.action.href}
              label={payload.action.label}
              variant="primary"
            />
          </div>
        ) : null}
      </div>
    </section>
  );
}

function FeaturedWork({
  payload,
  projects,
}: {
  payload: FeaturedWorkPayload;
  projects: Landing["featured_projects"];
}) {
  return (
    <section
      id={SECTION_IDS.featured_work}
      aria-labelledby="work-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="work-heading" fallback="Featured work">
          {payload.heading}
        </SectionHeading>
        <Introduction>{payload.introduction}</Introduction>
        <div className="mt-8 grid gap-6 lg:grid-cols-2">
          {projects.map((project) => {
            const cover = project.media.find(
              (item) => item.role === "cover",
            )?.media;

            return (
              <article
                key={project.id}
                className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-border bg-card"
              >
                {cover ? (
                  <SiteImage
                    media={cover}
                    fallbackAlt={project.title}
                    className="aspect-[16/9] w-full object-cover"
                  />
                ) : null}
                <div className="flex flex-1 flex-col gap-4 p-6">
                  <div>
                    <h3 className="break-words text-xl font-semibold">
                      {project.title}
                    </h3>
                    {project.category ? (
                      <p className="mt-1 text-xs font-medium uppercase tracking-wide text-muted">
                        {project.category.name}
                      </p>
                    ) : null}
                  </div>
                  <dl className="space-y-3 text-sm">
                    <div>
                      <dt className="font-semibold">Client need</dt>
                      <dd className="mt-1 whitespace-pre-line leading-6 text-muted">
                        {project.client_need}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-semibold">Work done</dt>
                      <dd className="mt-1 whitespace-pre-line leading-6 text-muted">
                        {project.work_done}
                      </dd>
                    </div>
                    {project.result ? (
                      <div>
                        <dt className="font-semibold">Result</dt>
                        <dd className="mt-1 whitespace-pre-line leading-6 text-muted">
                          {project.result}
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                  {project.technologies.length > 0 ? (
                    <ul
                      aria-label="Technologies"
                      className="flex flex-wrap gap-2 text-xs"
                    >
                      {project.technologies.map((technology) => (
                        <li
                          key={technology}
                          className="rounded-full border border-border px-2.5 py-1"
                        >
                          {technology}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function HowWeWork({ payload }: { payload: HowWeWorkPayload }) {
  const stages = payload.stages ?? [];
  const notes = [
    payload.code_ownership_note,
    payload.security_note,
    payload.uk_hours_note,
  ].filter((note): note is string => Boolean(note?.trim()));

  return (
    <section
      id={SECTION_IDS.how_we_work}
      aria-labelledby="how-we-work-heading"
      className="border-b border-border bg-card/40"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="how-we-work-heading" fallback="How we work">
          {payload.heading}
        </SectionHeading>
        <Introduction>{payload.introduction}</Introduction>
        {stages.length > 0 ? (
          <ol className="mt-8 grid gap-4 md:grid-cols-2">
            {stages.map((stage, index) => (
              <li
                key={`${stage.title}-${index}`}
                className="min-w-0 rounded-xl border border-border bg-card p-6"
              >
                <p className="text-xs font-medium uppercase tracking-wide text-muted">
                  Step {index + 1}
                </p>
                <h3 className="mt-2 break-words text-lg font-semibold">
                  {stage.title}
                </h3>
                <p className="mt-2 whitespace-pre-line text-sm leading-6 text-muted">
                  {stage.body}
                </p>
              </li>
            ))}
          </ol>
        ) : null}
        {notes.length > 0 ? (
          <ul className="mt-6 space-y-2 text-sm leading-6 text-muted">
            {notes.map((note) => (
              <li key={note} className="whitespace-pre-line">
                {note}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}

function About({ payload }: { payload: AboutPayload }) {
  return (
    <section
      id={SECTION_IDS.about}
      aria-labelledby="about-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-4xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="about-heading" fallback="About">
          {payload.heading}
        </SectionHeading>
        <p className="mt-4 whitespace-pre-line text-base leading-7 text-muted">
          {payload.body}
        </p>
      </div>
    </section>
  );
}

function Testimonials({
  payload,
  testimonials,
  logos,
}: {
  payload: TestimonialsPayload;
  testimonials: Landing["testimonials"];
  logos: Landing["client_logos"];
}) {
  return (
    <section
      id={SECTION_IDS.testimonials}
      aria-labelledby="testimonials-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="testimonials-heading" fallback="Testimonials">
          {payload.heading}
        </SectionHeading>
        <Introduction>{payload.introduction}</Introduction>
        {testimonials.length > 0 ? (
          <div className="mt-8 grid gap-4 md:grid-cols-2">
            {testimonials.map((testimonial) => {
              const attribution = [
                testimonial.attribution_name,
                testimonial.attribution_role,
                testimonial.attribution_organisation,
              ]
                .filter((value): value is string => Boolean(value?.trim()))
                .join(", ");

              return (
                <figure
                  key={testimonial.id}
                  className="min-w-0 rounded-xl border border-border bg-card p-6"
                >
                  <blockquote>
                    <p className="whitespace-pre-line text-base leading-7">
                      “{testimonial.quote}”
                    </p>
                  </blockquote>
                  <figcaption className="mt-4 text-sm text-muted">
                    {attribution}
                  </figcaption>
                </figure>
              );
            })}
          </div>
        ) : null}
        {logos.length > 0 ? (
          <div className="mt-10">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">
              Client organisations
            </h3>
            <ul className="mt-4 flex flex-wrap items-center gap-x-8 gap-y-4">
              {logos.map((logo) => {
                const content = (
                  <>
                    <SiteImage
                      media={logo.media}
                      fallbackAlt={logo.organisation_name}
                      className="h-10 w-auto max-w-40 object-contain"
                    />
                    <span className="text-sm font-medium">
                      {logo.organisation_name}
                    </span>
                  </>
                );

                return (
                  <li key={logo.id} className="min-w-0">
                    {logo.website_url &&
                    /^https?:\/\//i.test(logo.website_url) ? (
                      <a
                        href={logo.website_url}
                        rel="noreferrer"
                        className="inline-flex min-h-11 items-center gap-3 rounded-md px-1 focus-visible:outline-2 focus-visible:outline-offset-2"
                      >
                        {content}
                      </a>
                    ) : (
                      <div className="flex min-h-11 items-center gap-3 px-1">
                        {content}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ) : null}
      </div>
    </section>
  );
}

function Faqs({ payload, faqs }: { payload: FaqPayload; faqs: Landing["faqs"] }) {
  return (
    <section
      id={SECTION_IDS.faqs}
      aria-labelledby="faqs-heading"
      className="border-b border-border"
    >
      <div className="mx-auto w-full max-w-4xl px-4 py-14 sm:px-6 lg:px-8">
        <SectionHeading id="faqs-heading" fallback="FAQs">
          {payload.heading}
        </SectionHeading>
        <Introduction>{payload.introduction}</Introduction>
        <div className="mt-6 divide-y divide-border border-y border-border">
          {faqs.map((faq) => (
            <details key={faq.id} className="group">
              <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-4 py-3 font-medium focus-visible:outline-2 focus-visible:outline-offset-2">
                <span className="break-words">{faq.question}</span>
                <span aria-hidden="true" className="text-xl leading-none">
                  +
                </span>
              </summary>
              <p className="whitespace-pre-line pb-4 text-sm leading-6 text-muted">
                {faq.answer}
              </p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}

function Contact({
  payload,
  site,
  services,
  turnstileSiteKey,
}: {
  payload: ContactPayload | null;
  site: SiteSettings;
  services: Landing["services"];
  turnstileSiteKey: string;
}) {
  const telHref = site.phone
    ? `tel:${site.phone.replace(/[^\d+]/g, "")}`
    : null;

  return (
    <section
      id={SECTION_IDS.contact}
      aria-labelledby="contact-heading"
      className="border-b border-border bg-card/40"
    >
      <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:px-8">
        <div className="min-w-0">
          <SectionHeading id="contact-heading" fallback="Contact">
            {payload?.heading}
          </SectionHeading>
          <Introduction>{payload?.introduction}</Introduction>
          {payload?.response_time_text ? (
            <p className="mt-4 whitespace-pre-line text-sm leading-6 text-muted">
              {payload.response_time_text}
            </p>
          ) : null}
          {payload?.what_happens_next ? (
            <p className="mt-4 whitespace-pre-line text-sm leading-6 text-muted">
              {payload.what_happens_next}
            </p>
          ) : null}
          {payload?.calendar_link ? (
            <div className="mt-6">
              <ActionLink
                href={payload.calendar_link.href}
                label={payload.calendar_link.label}
                variant="secondary"
              />
            </div>
          ) : null}
          <div className="mt-6 space-y-1 text-sm">
            <p>
              Email{" "}
              <a
                href={`mailto:${site.contact_email}`}
                className="break-all font-medium underline underline-offset-4"
              >
                {site.contact_email}
              </a>
            </p>
            {site.phone && telHref && telHref.length > 4 ? (
              <p>
                Phone{" "}
                <a
                  href={telHref}
                  className="font-medium underline underline-offset-4"
                >
                  {site.phone}
                </a>
              </p>
            ) : null}
          </div>
        </div>
        <div className="min-w-0">
          <EnquiryForm
            privacyNotice={site.privacy_notice}
            services={services}
            contactEmail={site.contact_email}
            turnstileSiteKey={turnstileSiteKey}
            sourcePage="/#contact"
          />
        </div>
      </div>
    </section>
  );
}

function Section({
  section,
  landing,
  site,
  turnstileSiteKey,
}: {
  section: PageSection;
  landing: Landing;
  site: SiteSettings;
  turnstileSiteKey: string;
}) {
  const payload = section.payload;

  switch (payload.section_key) {
    case "hero":
      return <Hero payload={payload} />;
    case "proof_figures":
      return (
        <ProofFigures payload={payload} figures={landing.proof_figures} />
      );
    case "services":
      return <Services payload={payload} groups={landing.services} />;
    case "not_sure":
      return <NotSure payload={payload} />;
    case "featured_work":
      return (
        <FeaturedWork
          payload={payload}
          projects={landing.featured_projects}
        />
      );
    case "how_we_work":
      return <HowWeWork payload={payload} />;
    case "about":
      return <About payload={payload} />;
    case "testimonials":
      return (
        <Testimonials
          payload={payload}
          testimonials={landing.testimonials}
          logos={landing.client_logos}
        />
      );
    case "faqs":
      return <Faqs payload={payload} faqs={landing.faqs} />;
    case "contact":
      return (
        <Contact
          payload={payload}
          site={site}
          services={landing.services}
          turnstileSiteKey={turnstileSiteKey}
        />
      );
  }
}

export function LandingView({
  site,
  landing,
  turnstileSiteKey,
}: {
  site: SiteSettings;
  landing: Landing;
  turnstileSiteKey: string;
}) {
  const sections = orderedSections(landing.sections);
  const hasHero = sections.some(
    (section) => section.payload.section_key === "hero",
  );
  const hasContact = sections.some(
    (section) => section.payload.section_key === "contact",
  );
  const renderable = sections.filter((section) =>
    sectionHasContent(section, landing),
  );

  return (
    <main id="main-content">
      {!hasHero ? (
        <header className="border-b border-border">
          <div className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6 lg:px-8">
            <h1 className="max-w-3xl break-words text-4xl font-semibold tracking-tight sm:text-5xl">
              {site.legal_name}
            </h1>
          </div>
        </header>
      ) : null}
      {renderable.map((section) => (
        <Section
          key={section.key}
          section={section}
          landing={landing}
          site={site}
          turnstileSiteKey={turnstileSiteKey}
        />
      ))}
      {!hasContact ? (
        <Contact
          payload={null}
          site={site}
          services={landing.services}
          turnstileSiteKey={turnstileSiteKey}
        />
      ) : null}
    </main>
  );
}
