/* eslint-disable @next/next/no-img-element */

import ReactMarkdown, { type Components } from "react-markdown";
import rehypeSanitize from "rehype-sanitize";

const components: Components = {
  h1: ({ children }) => (
    <h2 className="mt-8 text-2xl font-semibold tracking-tight">{children}</h2>
  ),
  h2: ({ children }) => (
    <h2 className="mt-8 text-2xl font-semibold tracking-tight">{children}</h2>
  ),
  h3: ({ children }) => (
    <h3 className="mt-6 text-xl font-semibold tracking-tight">{children}</h3>
  ),
  h4: ({ children }) => (
    <h4 className="mt-5 text-lg font-semibold">{children}</h4>
  ),
  p: ({ children }) => <p className="mt-4 leading-7">{children}</p>,
  ul: ({ children }) => (
    <ul className="mt-4 list-disc space-y-1 pl-6">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="mt-4 list-decimal space-y-1 pl-6">{children}</ol>
  ),
  li: ({ children }) => <li className="leading-7">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote className="mt-4 border-l-4 border-border pl-4 text-muted">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-8 border-border" />,
  a: ({ href, children }) => {
    const external = typeof href === "string" && /^https?:\/\//i.test(href);

    return (
      <a
        href={href}
        className="font-medium underline underline-offset-4"
        {...(external ? { rel: "noreferrer" } : {})}
      >
        {children}
      </a>
    );
  },
  code: ({ children }) => (
    <code className="rounded bg-border/40 px-1 py-0.5 font-mono text-sm">
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="mt-4 overflow-x-auto rounded-md border border-border bg-card p-4 font-mono text-sm">
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className="mt-4 w-full overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">
        {children}
      </table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-border px-3 py-2 font-semibold">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-border px-3 py-2 align-top">{children}</td>
  ),
  img: ({ src, alt }) => (
    <img
      src={typeof src === "string" ? src : undefined}
      alt={alt ?? ""}
      loading="lazy"
      decoding="async"
      className="mt-4 h-auto max-w-full rounded-md border border-border"
    />
  ),
};

/**
 * CommonMark rendered on the server. Raw HTML is never parsed, and
 * rehype-sanitize removes dangerous URLs and attributes from the result.
 * Raw HTML is never parsed or injected by this component.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="max-w-none break-words text-base">
      <ReactMarkdown
        skipHtml
        rehypePlugins={[rehypeSanitize]}
        components={components}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
