import type { UserRole } from "./collections";

export type AdminSection = "media" | "approvals" | "enquiries" | "users" | "audit";

export type SectionMeta = {
  section: AdminSection;
  label: string;
  description: string;
  /** Contract role gate: the whole screen is Admin-only. */
  adminOnly: boolean;
  forbidden: string;
};

export const ADMIN_SECTIONS: Readonly<Record<AdminSection, SectionMeta>> = {
  media: {
    section: "media",
    label: "Media",
    description:
      "Library, direct uploads, alt text, visibility and signed URLs for private evidence.",
    adminOnly: false,
    forbidden: "",
  },
  approvals: {
    section: "approvals",
    label: "Approvals",
    description:
      "Client proof approvals for project and proof-item versions, with private evidence.",
    adminOnly: true,
    forbidden:
      "Approvals are Admin-only. Your Editor role can prepare content, but an Admin records, revokes and reviews client approvals.",
  },
  enquiries: {
    section: "enquiries",
    label: "Enquiries",
    description: "Enquiry queue, internal notes, first reply and CSV export.",
    adminOnly: true,
    forbidden:
      "Enquiries are personal data and the contract is Admin-only. Ask an Admin to handle this enquiry.",
  },
  users: {
    section: "users",
    label: "Users",
    description: "Staff accounts, invites, roles, resets and the last-Admin guard.",
    adminOnly: true,
    forbidden:
      "Staff accounts and invites are Admin-only. Ask an Admin to change access.",
  },
  audit: {
    section: "audit",
    label: "Audit",
    description: "Append-only audit log within the 12-month retention window.",
    adminOnly: true,
    forbidden:
      "The audit log is Admin-only. Ask an Admin to review it.",
  },
};

export const SECTION_ORDER: readonly AdminSection[] = [
  "media",
  "approvals",
  "enquiries",
  "users",
  "audit",
];

/**
 * Hidden navigation is not the security boundary; FastAPI still checks the role
 * and aal2. This only decides what a direct visit renders in the browser.
 */
export function canOpenSection(role: UserRole, section: AdminSection): boolean {
  return role === "Admin" || !ADMIN_SECTIONS[section].adminOnly;
}

export function sectionHref(section: AdminSection): string {
  return `/admin/${section}`;
}
