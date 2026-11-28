// @vitest-environment jsdom

import { describe, expect, it } from "vitest";

import { Turnstile } from "@/components/site/turnstile";
import { render, screen } from "@/test/react";

describe("Turnstile widget", () => {
  it("shows an honest configuration state and a fallback email when unset", () => {
    render(<Turnstile siteKey="" contactEmail="hello@example.test" />);

    expect(
      screen.getByText(/verification check is not configured/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "hello@example.test" }),
    ).toHaveAttribute("href", "mailto:hello@example.test");
    expect(document.querySelector("script")).toBeNull();
  });
});
