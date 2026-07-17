// Join class name fragments, dropping falsy values. Used across every UI
// primitive to compose conditional Tailwind classes.
export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}
