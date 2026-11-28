// @vitest-environment jsdom

import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { LegalPageView } from "@/components/site/legal-page-view";
import { testLegalPage } from "@/test/site";
import { render, screen } from "@/test/react";

describe("legal page", () => {
  it("renders the published title, version, effective date and Markdown", () => {
    render(
      <LegalPageView
        page={testLegalPage({
          body: "## Your rights\n\n- Access\n- Correction\n\n[Contact us](https://example.test/contact)",
        })}
      />,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: "Privacy notice" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Version 1/)).toBeInTheDocument();
    expect(screen.getByText("1 January 2026")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "Your rights" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(
      screen.getByRole("link", { name: "Contact us" }),
    ).toHaveAttribute("href", "https://example.test/contact");
  });

  it("sanitises hostile Markdown before it reaches the page", () => {
    render(
      <LegalPageView
        page={testLegalPage({
          body: `Safe text.

<script>window.__pwned = true</script>
<iframe src="https://evil.example"></iframe>
<img src="x" onerror="window.__pwned = true">

[bad](javascript:alert(1))`,
        })}
      />,
    );

    expect(screen.getByText("Safe text.")).toBeInTheDocument();
    expect(document.querySelector("script")).toBeNull();
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector('a[href^="javascript"]')).toBeNull();
    expect(screen.queryByText(/__pwned/)).toBeNull();
  });

  it("falls back to the fixed label when the CMS title is blank", () => {
    render(<LegalPageView page={testLegalPage({ title: "   " })} />);

    expect(
      screen.getByRole("heading", { level: 1, name: "Privacy notice" }),
    ).toBeInTheDocument();
  });

  it("links back to the home page", () => {
    render(<LegalPageView page={testLegalPage()} />);

    expect(
      screen.getByRole("link", { name: "Back to home" }),
    ).toHaveAttribute("href", "/");
  });
});
