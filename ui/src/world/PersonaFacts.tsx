// A persona at a glance: what they do for fun, what they like and what puts
// them off, taken straight from their profile. Short whole items only; a long
// one is skipped rather than cut off.

import { Fragment } from 'react';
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
    <dl className={cn('grid grid-cols-[max-content_minmax(0,1fr)] gap-x-3 gap-y-1.5 text-[13px] leading-[1.35]', className)}>
      {rows.map((row) => (
        <Fragment key={row.label}>
          <dt className="font-semibold text-ink-black">{row.label}</dt>
          <dd className="flex min-w-0 flex-col gap-0.5 text-graphite">
            {row.items.map((item) => (
              <span key={item}>{item}</span>
            ))}
          </dd>
        </Fragment>
      ))}
    </dl>
  );
}
