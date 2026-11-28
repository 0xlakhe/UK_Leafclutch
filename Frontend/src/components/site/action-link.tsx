import Link from "next/link";

import {
  isContactHref,
  isExternalHref,
  isSafeHref,
} from "@/lib/site/links";

const BASE =
  "inline-flex min-h-11 items-center justify-center rounded-md px-4 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2";

const VARIANTS = {
  primary: "bg-foreground text-background hover:opacity-90",
  secondary: "border border-border bg-card hover:bg-border/30",
} as const;

export function ActionLink({
  href,
  label,
  variant = "primary",
}: {
  href: string;
  label: string;
  variant?: keyof typeof VARIANTS;
}) {
  if (!isSafeHref(href) || !label.trim()) {
    return null;
  }

  const className = `${BASE} ${VARIANTS[variant]}`;

  if (isContactHref(href) || isExternalHref(href)) {
    return (
      <a
        href={href}
        className={className}
        {...(isExternalHref(href) ? { rel: "noreferrer" } : {})}
      >
        {label}
      </a>
    );
  }

  return (
    <Link href={href} className={className}>
      {label}
    </Link>
  );
}
