// The pages and files a persona was built from, as short citations the way a
// report lists them ("Form 8-K, McDonald's Corp, 2026 (sec.gov)"), each linked
// to its source. Shows a few, with the rest one click away.

import { useState } from 'react';
import { usePersonaSources } from '../lib/agora';

export function PersonaSources({ personaId, show = 3 }: { personaId: string; show?: number }) {
  const { data } = usePersonaSources(personaId);
  const [all, setAll] = useState(false);
  if (!data?.length) return null;
  const visible = all ? data : data.slice(0, show);
  return (
    <div className="flex flex-col gap-1 text-[12px] leading-[1.35]" onClick={(event) => event.stopPropagation()}>
      <span className="font-medium text-smoke">Built from these sources</span>
      <ol className="flex flex-col gap-0.5">
        {visible.map((s, i) => {
          const label = s.citation ?? s.title;
          return (
            <li key={s.id} className="flex min-w-0 gap-1.5">
              <span className="shrink-0 text-smoke tabular-nums">{i + 1}.</span>
              {s.url ? (
                <a
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                  title={s.title}
                  className="min-w-0 truncate text-graphite underline decoration-black/15 underline-offset-2 hover:text-ink-black hover:decoration-current"
                >
                  {label}
                </a>
              ) : (
                <span className="min-w-0 truncate text-graphite" title={s.title}>
                  {label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {data.length > show ? (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            setAll(!all);
          }}
          className="w-fit text-smoke hover:text-ink-black"
        >
          {all ? 'Show fewer' : `and ${data.length - show} more`}
        </button>
      ) : null}
    </div>
  );
}
