// @vitest-environment jsdom

import { describe, expect, it } from "vitest";

import { Markdown } from "@/components/site/markdown";
import { render, screen } from "@/test/react";

describe("legal Markdown", () => {
  it("renders CommonMark headings, lists and links", () => {
    render(
      <Markdown>{`## Your rights

- Access
- Correction

Read the [ICO guidance](https://ico.org.uk/).`}</Markdown>,
    );

    expect(
      screen.getByRole("heading", { level: 2, name: "Your rights" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(
      screen.getByRole("link", { name: "ICO guidance" }),
    ).toHaveAttribute("href", "https://ico.org.uk/");
  });

  it("drops raw HTML instead of injecting it", () => {
    render(
      <Markdown>
        {`Before

<script>window.__pwned = true</script>
<img src="x" onerror="window.__pwned = true">
<iframe src="https://evil.example"></iframe>

After`}
      </Markdown>,
    );

    expect(document.querySelector("script")).toBeNull();
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.querySelector("img")).toBeNull();
    expect(screen.queryByText(/__pwned/)).toBeNull();
    expect(screen.getByText("Before")).toBeInTheDocument();
    expect(screen.getByText("After")).toBeInTheDocument();
  });

  it("removes script URLs from Markdown links", () => {
    render(<Markdown>{`[bad](javascript:alert(1))`}</Markdown>);

    expect(screen.getByText("bad")).toBeInTheDocument();
    expect(document.querySelector('a[href^="javascript"]')).toBeNull();
  });
});
