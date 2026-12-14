"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import type { UserRole } from "@/lib/admin/collections";
import {
  ADMIN_SECTIONS,
  SECTION_ORDER,
  canOpenSection,
  type AdminSection,
} from "@/lib/admin/sections";

type NavLink = {
  href: string;
  label: string;
  section?: AdminSection;
};

const LINKS: readonly NavLink[] = [
  {
    href: "/admin",
    label: "Today",
  },
  {
    href: "/admin/content",
    label: "Content",
  },
  ...SECTION_ORDER.map((section) => ({
    href: `/admin/${section}`,
    label: ADMIN_SECTIONS[section].label,
    section,
  })),
];

export function adminNavLinks(role: UserRole): NavLink[] {
  return LINKS.filter(
    (link) => !link.section || canOpenSection(role, link.section),
  );
}

export function AdminNav({ role }: { role: UserRole }) {
  const pathname = usePathname();
  const links = adminNavLinks(role);

  return (
    <nav
      aria-label="Admin sections"
      className="flex flex-wrap gap-1 lg:block lg:space-y-0.5"
    >
      {links.map((link) => {
        const active =
          pathname === link.href ||
          (link.href !== "/admin" && pathname.startsWith(`${link.href}/`));

        return (
          <Link
            key={link.href}
            href={link.href}
            aria-current={active ? "page" : undefined}
            className={`flex min-h-11 items-center rounded-md px-3 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 ${
              active
                ? "font-semibold text-foreground underline decoration-2 underline-offset-[10px]"
                : "text-muted hover:bg-card hover:text-foreground"
            }`}
          >
            {link.label}
          </Link>
        );
      })}
    </nav>
  );
}
