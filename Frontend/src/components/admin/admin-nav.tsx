"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import type { UserRole } from "@/lib/admin/collections";

type NavLink = {
  href: string;
  label: string;
  description: string;
  adminOnly?: boolean;
};

const LINKS: readonly NavLink[] = [
  {
    href: "/admin/content",
    label: "Content",
    description: "Collections, drafts, review and publishing.",
  },
  {
    href: "/admin/media",
    label: "Media",
    description: "Library, uploads and signed URLs (F5).",
  },
  {
    href: "/admin/approvals",
    label: "Approvals",
    description: "Client proof approvals (F5).",
  },
  {
    href: "/admin/enquiries",
    label: "Enquiries",
    description: "Enquiry queue and replies (F5).",
    adminOnly: true,
  },
  {
    href: "/admin/users",
    label: "Users",
    description: "Staff, invites and roles (F5).",
    adminOnly: true,
  },
  {
    href: "/admin/audit",
    label: "Audit",
    description: "Append-only audit log (F5).",
    adminOnly: true,
  },
];

export function adminNavLinks(role: UserRole): NavLink[] {
  return LINKS.filter((link) => !link.adminOnly || role === "Admin");
}

export function AdminNav({ role }: { role: UserRole }) {
  const pathname = usePathname();
  const links = adminNavLinks(role);

  return (
    <nav aria-label="Admin sections" className="space-y-1">
      {links.map((link) => {
        const active =
          pathname === link.href ||
          (link.href !== "/admin" && pathname.startsWith(`${link.href}/`));

        return (
          <Link
            key={link.href}
            href={link.href}
            aria-current={active ? "page" : undefined}
            className={`block rounded-md px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 ${
              active
                ? "bg-foreground font-medium text-background"
                : "text-foreground hover:bg-card"
            }`}
          >
            <span className="block">{link.label}</span>
            <span
              className={`mt-0.5 block text-xs ${
                active ? "text-background/80" : "text-muted"
              }`}
            >
              {link.description}
            </span>
          </Link>
        );
      })}
    </nav>
  );
}
