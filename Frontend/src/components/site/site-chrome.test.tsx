// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { SiteFooter } from "@/components/site/site-footer";
import { SiteHeader } from "@/components/site/site-header";
import {
  ContentUnavailable,
  NotFoundContent,
  PublicUnavailable,
} from "@/components/site/site-notices";
import { TEST_SITE } from "@/test/site";
import { render, screen } from "@/test/react";

describe("site chrome", () => {
  it("renders the skip link, header navigation and footer contact details", () => {
    render(
      <>
        <SiteHeader site={TEST_SITE} />
        <SiteFooter site={TEST_SITE} />
      </>,
    );

    expect(
      screen.getByRole("link", { name: "Skip to main content" }),
    ).toHaveAttribute("href", "#main-content");
    expect(
      screen.getByRole("link", { name: "Contact" }),
    ).toHaveAttribute("href", "/#contact");
    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
    expect(screen.getByText("Monday")).toBeInTheDocument();
    expect(screen.getByText("09:00–17:00")).toBeInTheDocument();
    expect(screen.getByText("Sunday")).toBeInTheDocument();
    expect(screen.getByText("Closed")).toBeInTheDocument();
  });

  it("links only published legal pages at their fixed routes", () => {
    render(<SiteFooter site={TEST_SITE} />);

    expect(
      screen.getByRole("link", { name: "Privacy notice" }),
    ).toHaveAttribute("href", "/privacy");
    expect(
      screen.getByRole("link", { name: "Cookie notice" }),
    ).toHaveAttribute("href", "/cookies");
    expect(
      screen.getByRole("link", { name: "Terms" }),
    ).toHaveAttribute("href", "/terms");
    expect(
      screen.getByRole("link", { name: "Accessibility" }),
    ).toHaveAttribute("href", "/accessibility");
    expect(
      screen.getByRole("link", { name: "Version 1" }),
    ).toHaveAttribute("href", "/privacy");
  });

  it("shows an unpublished state without inventing contact details", () => {
    render(<PublicUnavailable state="unpublished" />);

    expect(
      screen.getByRole("heading", {
        name: "This site is not published yet",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("shows an unavailable state with a retry link", () => {
    render(<PublicUnavailable state="unavailable" />);

    expect(
      screen.getByRole("heading", {
        name: "This site is temporarily unavailable",
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute(
      "href",
      "/",
    );
  });

  it("renders the 404 message and a home link", () => {
    render(<NotFoundContent />);

    expect(
      screen.getByRole("heading", { name: "Page not found" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Go to the home page" }),
    ).toHaveAttribute("href", "/");
  });

  it("renders a content-unavailable state with the site contact email", () => {
    render(
      <ContentUnavailable
        title="Content not published yet"
        message="This page has not been published."
        contactEmail="hello@example.test"
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Content not published yet" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
  });
});
