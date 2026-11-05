// Nora's creator collaboration ideas: the kinds of creators worth working
// with, who they reach and why, with search links to find real people. Nora
// only names a specific creator when one appears in the evidence.

import { Link } from 'react-router-dom';
import { ExternalLink, Loader2, Users } from 'lucide-react';
import type { CollabIdea } from '../lib/api';
import { useCollabs, useDraftCollabs } from '../lib/queries';

const CITE_RE = /\s*\[E:\s*([A-Za-z0-9_]+)\]/g;

function Chip({ children }: { children: string }) {
  return (
    <span className="rounded-[6px] bg-ink-black/5 px-2 py-0.5 text-[12px] font-medium text-graphite">
      {children}
    </span>
  );
}

function CollabCard({ idea }: { idea: CollabIdea }) {
  const cites = [...idea.why.matchAll(CITE_RE)].map((m) => m[1]);
  const why = idea.why.replace(CITE_RE, '').trim();
  return (
    <article className="flex flex-col gap-4 rounded-[14px] bg-paper-white p-5 shadow-hairline">
      <div className="flex flex-col gap-2">
        <h3 className="font-display text-[21px] leading-[1.2] text-ink-black">{idea.archetype}</h3>
        <div className="flex flex-wrap gap-1.5">
          {idea.platform ? <Chip>{idea.platform}</Chip> : null}
          {idea.follower_range ? <Chip>{`${idea.follower_range} followers`}</Chip> : null}
        </div>
      </div>

      {idea.persona_names.length ? (
        <p className="flex flex-wrap items-center gap-1 text-[14px] text-graphite">
          <Users size={14} className="text-smoke" aria-hidden="true" />
          Reaches:{' '}
          {idea.persona_names.map((name, i) => {
            const id = idea.persona_ids[i];
            return (
              <span key={name}>
                {id ? (
                  <Link to={`/personas/${id}`} className="font-medium text-signal-blue hover:underline">
                    {name}
                  </Link>
                ) : (
                  name
                )}
                {i < idea.persona_names.length - 1 ? ',' : ''}
              </span>
            );
          })}
        </p>
      ) : null}

      {why ? (
        <p className="text-[15px] leading-[1.5] text-graphite">
          {why}
          {cites.length ? (
            <sup className="ml-1 text-[11px] text-smoke" title={cites.join(', ')}>
              {cites.length} source{cites.length === 1 ? '' : 's'}
            </sup>
          ) : null}
        </p>
      ) : null}

      {idea.formats.length ? (
        <div className="flex flex-wrap gap-1.5">
          {idea.formats.map((f) => (
            <Chip key={f}>{f}</Chip>
          ))}
        </div>
      ) : null}

      {idea.hooks.length ? (
        <ul className="flex flex-col gap-1.5 border-l-2 border-ink-black/10 pl-3">
          {idea.hooks.slice(0, 3).map((hook) => (
            <li key={hook} className="text-[15px] italic text-ink-black">
              “{hook}”
            </li>
          ))}
        </ul>
      ) : null}

      {idea.named_creators.length ? (
        <div className="flex flex-col gap-1">
          <span className="text-[12px] font-medium text-smoke">Mentioned in your evidence</span>
          <div className="flex flex-wrap gap-1.5">
            {idea.named_creators.map((c) => (
              <span key={c.name} title={`Source: ${c.evidence_id}`} className="rounded-[6px] border border-ink-black/15 px-2 py-0.5 text-[13px] text-ink-black">
                {c.name}
              </span>
            ))}
          </div>
        </div>
      ) : null}

      {idea.search.length ? (
        <div className="mt-auto flex flex-wrap gap-2 pt-1">
          {idea.search.map((s) => (
            <a
              key={s.url}
              href={s.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-[9px] border border-ink-black/15 px-3 py-1.5 text-[13px] font-medium text-ink-black hover:border-ink-black/40"
            >
              {s.label} <ExternalLink size={12} aria-hidden="true" />
            </a>
          ))}
        </div>
      ) : null}
    </article>
  );
}

/** "Creators to work with": the empty state, Nora's button, and the idea cards. */
export function Collabs() {
  const collabs = useCollabs();
  const draft = useDraftCollabs();
  // Until the endpoint exists (or on any error) treat it as "no ideas yet".
  const ideas = collabs.error ? [] : (collabs.data?.ideas ?? []);

  return (
    <div className="flex flex-col gap-5">
      <p className="max-w-[720px] text-[14px] text-smoke">
        Nora suggests creator types, not specific people. She only names a creator if they appear
        in your evidence. Check reach and fit before contacting anyone.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => draft.mutate()}
          disabled={draft.isPending}
          className="inline-flex items-center gap-2 rounded-[9px] bg-ink-black px-4 py-2.5 text-[14px] font-medium text-paper-white hover:bg-signal-blue disabled:opacity-50"
        >
          {draft.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
          {ideas.length ? 'Suggest again (uses AI credits)' : 'Suggest creators (uses AI credits)'}
        </button>
        {draft.isPending ? (
          <span className="text-[15px] italic text-smoke">Nora is thinking about creators…</span>
        ) : null}
        {draft.error ? <span className="text-[14px] text-signal-blue">{draft.error.message}</span> : null}
      </div>
      {collabs.isLoading ? null : ideas.length === 0 ? (
        <p className="text-[16px] italic text-smoke">No creator ideas yet.</p>
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {ideas.map((idea) => (
            <CollabCard key={idea.id} idea={idea} />
          ))}
        </div>
      )}
    </div>
  );
}
