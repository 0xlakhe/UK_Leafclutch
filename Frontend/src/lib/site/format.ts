const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** Formats the API's `YYYY-MM-DD` date without shifting it into another day. */
export function formatEffectiveDate(value: string): string {
  const date = new Date(`${value}T00:00:00Z`);

  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}

/** Human wording for a `Retry-After` value, used by the enquiry form. */
export function formatWait(seconds: number | undefined): string | null {
  if (seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return null;
  }

  const rounded = Math.ceil(seconds);

  if (rounded < 60) {
    return `${rounded} second${rounded === 1 ? "" : "s"}`;
  }

  if (rounded < 3_600) {
    const minutes = Math.ceil(rounded / 60);
    return `${minutes} minute${minutes === 1 ? "" : "s"}`;
  }

  const hours = Math.ceil(rounded / 3_600);
  return `${hours} hour${hours === 1 ? "" : "s"}`;
}
