// A persona at a glance: what they do for fun, what they like and what puts
// them off, taken straight from their profile. Short whole items only; a long
// one is skipped rather than cut off.

import { cn } from '../lib/cn';

function short(value: unknown, limit = 2, longest = 44): string[] {
  if (!Array.isArray(value)) return [];
  const items = value.map((v) => String(v).trim()).filter((v) => v && v.length <= longest);
  return items.slice(0, limit).map((v) => v.charAt(0).toUpperCase() + v.slice(1));
}

export function personaFacts(profile: Record<string, unknown> | undefined): { label: string; items: string[] }[] {
  if (!profile) return [];
  const prefs = (profile.preferences ?? {}) as Record<string, unknown>;
  const rows = [
    { label: 'Hobbies', items: short(profile.hobbies) },
    { label: 'Likes', items: short(profile.likes ?? prefs.likes) },
    { label: 'Dislikes', items: short(profile.dislikes ?? prefs.dislikes) },
  ];
  return rows.filter((row) => row.items.length > 0);
}

export function PersonaFacts({ profile, className }: { profile: Record<string, unknown> | undefined; className?: string }) {
  const rows = personaFacts(profile);
  if (!rows.length) return null;
  return (
    <dl className={cn('flex flex-col gap-1 text-[13px] leading-[1.35]', className)}>
      {rows.map((row) => (
        <div key={row.label} className="flex gap-1.5">
          <dt className="shrink-0 font-semibold text-ink-black">{row.label}:</dt>
          <dd className="min-w-0 text-graphite">{row.items.join(' · ')}</dd>
        </div>
      ))}
    </dl>
  );
}
