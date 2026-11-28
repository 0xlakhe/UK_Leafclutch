import Link from "next/link";

import type { components } from "@/lib/api/schema";
import type { SiteSettings } from "@/lib/site/content";
import {
  LEGAL_PAGE_LABELS,
  isLegalPageKey,
  legalPath,
} from "@/lib/site/legal";
import {
  isContactHref,
  isExternalHref,
  isSafeHref,
} from "@/lib/site/links";

type WorkingHour = components["schemas"]["WorkingHour"];
type FooterLink = components["schemas"]["FooterLink"];

function Hours({ hours }: { hours: WorkingHour[] }) {
  if (hours.length === 0) {
    return null;
  }

  return (
    <dl className="mt-3 space-y-1 text-sm">
      {hours.map((hour, index) => (
        <div
          key={`${hour.day}-${index}`}
          className="flex flex-wrap justify-between gap-2"
        >
          <dt>{hour.day}</dt>
          <dd className="text-muted">
            {hour.closed
              ? "Closed"
              : hour.opens && hour.closes
                ? `${hour.opens}–${hour.closes}`
                : "Open"}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function FooterLinkItem({ link }: { link: FooterLink }) {
  if (!isSafeHref(link.href) || !link.label.trim()) {
    return null;
  }

  if (isExternalHref(link.href) || isContactHref(link.href)) {
    return (
      <a
        href={link.href}
        className="inline-flex min-h-11 items-center underline underline-offset-4"
        {...(isExternalHref(link.href) ? { rel: "noreferrer" } : {})}
      >
        {link.label}
      </a>
    );
  }

  return (
    <Link
      href={link.href}
      className="inline-flex min-h-11 items-center underline underline-offset-4"
    >
      {link.label}
    </Link>
  );
}

export function SiteFooter({ site }: { site: SiteSettings }) {
  const telHref = site.phone
    ? `tel:${site.phone.replace(/[^\d+]/g, "")}`
    : null;

  return (
    <footer className="mt-16 border-t border-border bg-card/40">
      <div className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-8">
        <section aria-labelledby="footer-contact-heading" className="min-w-0">
          <h2
            id="footer-contact-heading"
            className="text-sm font-semibold uppercase tracking-wide text-muted"
          >
            Contact
          </h2>
          <address className="mt-3 whitespace-pre-line text-sm not-italic">
            <span className="block font-medium">{site.legal_name}</span>
            <span className="mt-1 block text-muted">
              {site.geographic_address}
            </span>
            <a
              href={`mailto:${site.contact_email}`}
              className="mt-3 inline-flex min-h-11 items-center break-all underline underline-offset-4"
            >
              {site.contact_email}
            </a>
            {site.phone && telHref && telHref.length > 4 ? (
              <a
                href={telHref}
                className="flex min-h-11 items-center underline underline-offset-4"
              >
                {site.phone}
              </a>
            ) : null}
          </address>
        </section>

        {site.working_hours.length > 0 ? (
          <section aria-labelledby="footer-hours-heading" className="min-w-0">
            <h2
              id="footer-hours-heading"
              className="text-sm font-semibold uppercase tracking-wide text-muted"
            >
              Working hours
            </h2>
            <Hours hours={site.working_hours} />
          </section>
        ) : null}

        <section aria-labelledby="footer-legal-heading" className="min-w-0">
          <h2
            id="footer-legal-heading"
            className="text-sm font-semibold uppercase tracking-wide text-muted"
          >
            Legal
          </h2>
          <ul className="mt-3 space-y-1 text-sm">
            {site.legal_pages.map((page) => {
              if (!isLegalPageKey(page.key)) {
                return null;
              }

              return (
                <li key={page.key}>
                  <Link
                    href={legalPath(page.key)}
                    className="inline-flex min-h-11 items-center underline underline-offset-4"
                  >
                    {page.title || LEGAL_PAGE_LABELS[page.key]}
                  </Link>
                </li>
              );
            })}
          </ul>
          {site.privacy_notice ? (
            <p className="mt-1 text-xs text-muted">
              Privacy notice:{" "}
              <Link
                href={legalPath("privacy")}
                className="underline underline-offset-4"
              >
                {site.privacy_notice.version_label}
              </Link>
            </p>
          ) : null}
        </section>

        {site.footer_links.length > 0 ? (
          <nav aria-labelledby="footer-links-heading" className="min-w-0">
            <h2
              id="footer-links-heading"
              className="text-sm font-semibold uppercase tracking-wide text-muted"
            >
              More
            </h2>
            <ul className="mt-3 space-y-1 text-sm">
              {site.footer_links.map((link) => (
                <li key={`${link.label}-${link.href}`}>
                  <FooterLinkItem link={link} />
                </li>
              ))}
            </ul>
          </nav>
        ) : null}
      </div>

      <div className="border-t border-border">
        <div className="mx-auto w-full max-w-6xl space-y-1 px-4 py-6 text-xs text-muted sm:px-6 lg:px-8">
          <p>
            © {new Date().getFullYear()} {site.legal_name}
          </p>
          {site.registration_number || site.home_registry ? (
            <p>
              Registered in {site.country_of_incorporation}
              {site.home_registry ? ` (${site.home_registry})` : ""}
              {site.registration_number
                ? `, company number ${site.registration_number}`
                : ""}
              .
            </p>
          ) : null}
          {site.vat_number ? <p>VAT number {site.vat_number}.</p> : null}
        </div>
      </div>
    </footer>
  );
}
