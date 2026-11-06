// The pages and files a persona was built from, by name, with links, in place
// of a bare count ("6 web pages"). Shows a few, with the rest one click away.

import { useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { usePersonaSources } from '../lib/agora';

export function PersonaSources({ personaId, show = 3 }: { personaId: string; show?: number }) {
  const { data } = usePersonaSources(personaId);
  const [all, setAll] = useState(false);
  if (!data?.length) return null;
  // Different pages first; repeated titles (several filings) get their file name.
  const seen = new Map<string, number>();
  const ranked = data
    .map((s) => {
      const n = seen.get(s.title) ?? 0;
      seen.set(s.title, n + 1);
      return { ...s, n };
    })
    .sort((a, b) => a.n - b.n);
  const label = (s: (typeof ranked)[number]) => {
    if ((seen.get(s.title) ?? 0) < 2 || !s.url) return s.title;
    const tail = s.url.replace(/[?#].*$/, '').split('/').filter(Boolean).pop() ?? '';
    return tail ? `${s.title} (${decodeURIComponent(tail).slice(0, 32)})` : s.title;
  };
  const visible = all ? ranked : ranked.slice(0, show);
  return (
    <div className="flex flex-col gap-1 text-[12px] leading-[1.35]" onClick={(event) => event.stopPropagation()}>
      <span className="font-medium text-smoke">Built from these sources</span>
      <ul className="flex flex-col gap-0.5">
        {visible.map((s) => (
          <li key={s.id} className="min-w-0 truncate">
            {s.url ? (
              <a
                href={s.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex max-w-full items-center gap-1 text-graphite hover:text-ink-black hover:underline"
                title={label(s)}
              >
                <span className="truncate">{label(s)}</span>
                <ExternalLink size={10} className="shrink-0" aria-hidden="true" />
              </a>
            ) : (
              <span className="text-graphite">{label(s)}</span>
            )}
            {s.domain ? <span className="text-smoke"> · {s.domain}</span> : null}
          </li>
        ))}
      </ul>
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
