// Shared date/time formatters. One implementation so every page renders
// timestamps identically (previously duplicated across six pages).

/** Render an ISO timestamp as "Aug 13, 2026". Falls back to the raw string. */
export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
}

/** Render an ISO timestamp as "Aug 13" for chart axis ticks. */
export function formatDay(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

/** Render an ISO timestamp as a short clock time, e.g. "3:07 PM". */
export function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}
