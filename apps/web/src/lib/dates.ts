/** A moment's date where the reader is: "6 December 2026", from an ISO timestamp. */
export function formatLocalDate(isoDateTime: string): string {
  return new Date(isoDateTime).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

/** A date as people write it: "1 January 2024", from an ISO date ("2024-01-01"). */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/**
 * When something later today or soon after happens, in the reader's own time and words:
 * "at 1:00 PM", "tomorrow at 1:00 PM", or "on 6 December at 1:00 PM".
 */
export function formatLocalTime(
  isoDateTime: string,
  now: Date = new Date(),
  locale?: string,
): string {
  const moment = new Date(isoDateTime);
  const time = moment.toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit" });
  const day = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const days = Math.round((day(moment).getTime() - day(now).getTime()) / 86_400_000);
  if (days <= 0) return `at ${time}`;
  if (days === 1) return `tomorrow at ${time}`;
  const date = moment.toLocaleDateString("en-GB", { day: "numeric", month: "long" });
  return `on ${date} at ${time}`;
}
