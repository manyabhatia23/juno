// Where a persona came from, as one quiet line of short citations
// ("Sources: Form 8-K, McDonald's Corp (sec.gov) · Quartz, Q3 earnings (qz.com)"),
// each underlined and linked to the page it was pulled from.

import { Fragment, useState } from 'react';
import { usePersonaSources } from '../lib/agora';

/** Keep a citation short: "Long publisher and title… (domain)". */
function brief(label: string, max = 46): string {
  if (label.length <= max) return label;
  const m = /^(.*)\s(\([^()]+\))$/.exec(label);
  const [text, domain] = m ? [m[1], m[2]] : [label, ''];
  const room = Math.max(16, max - domain.length - 2);
  const cut = text.length > room ? `${text.slice(0, room).replace(/[\s,.;:]+\S*$/, '')}…` : text;
  return domain ? `${cut} ${domain.length > 24 ? '' : domain}`.trim() : cut;
}

export function PersonaSources({ personaId, show = 4 }: { personaId: string; show?: number }) {
  const { data } = usePersonaSources(personaId);
  const [all, setAll] = useState(false);
  if (!data?.length) return null;
  const visible = all ? data : data.slice(0, show);
  return (
    <p className="text-[12px] leading-[1.5] text-smoke" onClick={(event) => event.stopPropagation()}>
      Sources:{' '}
      {visible.map((s, i) => {
        const label = brief(s.citation ?? s.title);
        return (
          <Fragment key={s.id}>
            {i > 0 ? ' · ' : null}
            {s.url ? (
              <a
                href={s.url}
                target="_blank"
                rel="noreferrer"
                title={s.title}
                className="text-graphite underline decoration-black/25 underline-offset-2 hover:text-ink-black hover:decoration-current"
              >
                {label}
              </a>
            ) : (
              <span className="text-graphite" title={s.title}>
                {label}
              </span>
            )}
          </Fragment>
        );
      })}
      {data.length > show ? (
        <>
          {' '}
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              setAll(!all);
            }}
            className="text-smoke underline-offset-2 hover:text-ink-black hover:underline"
          >
            {all ? 'fewer' : `+${data.length - show} more`}
          </button>
        </>
      ) : null}
    </p>
  );
}
