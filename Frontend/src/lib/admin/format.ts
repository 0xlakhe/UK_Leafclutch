import type { components } from "@/lib/api/schema";

export type Approval = components["schemas"]["Approval"];
export type ApprovalState = "active" | "expired" | "revoked";
export type MediaVisibility = components["schemas"]["Media"]["visibility"];

export const NOT_RECORDED = "Not recorded";

const dateTimeFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/London",
});

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeZone: "Europe/London",
});

/** London civil date-time parts, used for `datetime-local` round trips. */
const londonInputFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Europe/London",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function parse(value?: string | null): Date | null {
  if (!value) {
    return null;
  }

  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(value?: string | null): string {
  const date = parse(value);
  return date ? dateTimeFormatter.format(date) : NOT_RECORDED;
}

export function formatDate(value?: string | null): string {
  const date = parse(value);
  return date ? dateFormatter.format(date) : NOT_RECORDED;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return NOT_RECORDED;
  }

  if (bytes < 1024) {
    return `${Math.round(bytes)} B`;
  }

  const kilobytes = bytes / 1024;

  if (kilobytes < 1024) {
    return `${Math.round(kilobytes)} KB`;
  }

  const megabytes = kilobytes / 1024;
  const rounded = Math.round(megabytes * 10) / 10;

  return `${Number.isInteger(rounded) ? rounded.toFixed(0) : rounded} MB`;
}

export function approvalState(
  approval: Pick<Approval, "active" | "revoked_at">,
): ApprovalState {
  if (approval.revoked_at) {
    return "revoked";
  }

  return approval.active ? "active" : "expired";
}

export function approvalStateLabel(state: ApprovalState): string {
  if (state === "active") {
    return "Active";
  }

  return state === "revoked" ? "Revoked" : "Expired";
}

export function mediaVisibilityLabel(visibility: MediaVisibility): string {
  return visibility === "public" ? "Public" : "Private";
}

function londonParts(instant: number): string {
  const parts = londonInputFormatter.formatToParts(new Date(instant));
  const value = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value ?? "";

  return `${value("year")}-${value("month")}-${value("day")}T${value("hour")}:${value("minute")}`;
}

/**
 * `datetime-local` has no zone. Staff work in London time, so the input is
 * interpreted as Europe/London. Both GMT and BST are tried; a wall-clock time
 * that exists in neither (the spring-forward gap) is rejected. The repeated
 * autumn hour resolves to GMT.
 */
export function londonDateTimeToIso(local: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) {
    return null;
  }

  const [datePart, timePart] = local.split("T") as [string, string];
  const [year, month, day] = datePart.split("-").map(Number) as [
    number,
    number,
    number,
  ];
  const [hour, minute] = timePart.split(":").map(Number) as [number, number];
  const asUtc = Date.UTC(year, month - 1, day, hour, minute);

  const check = new Date(asUtc);

  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day ||
    check.getUTCHours() !== hour ||
    check.getUTCMinutes() !== minute
  ) {
    return null;
  }

  for (const offsetMinutes of [0, 60]) {
    const instant = asUtc - offsetMinutes * 60 * 1000;

    if (londonParts(instant) === local) {
      return new Date(instant).toISOString();
    }
  }

  return null;
}

export function isoToLondonLocal(value?: string | null): string {
  const date = parse(value);
  return date ? londonParts(date.getTime()) : "";
}

export function todayInLondon(now: Date = new Date()): string {
  const parts = londonInputFormatter.formatToParts(now);
  const value = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value ?? "";

  return `${value("year")}-${value("month")}-${value("day")}`;
}
