// Nora's creators, laid out the way the team's own influencer pitch is: each
// niche has a short name, why it matters (Relevance) and why people would
// believe it (Resonance), then the top three creators in it as small cards.
// A card opens the full detail, where "Research this creator" builds a
// dossier from a web search (every item linked). Tier tabs filter the roster,
// and a budget planner splits money across tiers, each with its job.

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { AlertTriangle, CircleHelp, ExternalLink, Loader2, Search, ShieldCheck, Users, X } from 'lucide-react';
import { cn } from '../lib/cn';
import {
  postUrls,
  useCollabPlan,
  useCreatorDossier,
  useCreatorPhotos,
  type CollabWithCreators,
  type Creator,
  type SourcedItem,
} from '../lib/nora';
import { useCollabs, useDraftCollabs } from '../lib/queries';

const CITE_RE = /\s*\[E:\s*([A-Za-z0-9_]+)\]/g;
const EM_DASH_RE = /\s*[—―]\s*/g;

/** Text as Nora shows it: no citation tags, no em dashes. */
function plain(text: string | null | undefined): string {
  return (text ?? '').replace(CITE_RE, '').replace(EM_DASH_RE, ', ').trim();
}

const TIERS = [
  { id: 'macro', label: 'Macro', range: '500K to 1M+' },
  { id: 'mid', label: 'Mid', range: '100K to 500K' },
  { id: 'micro', label: 'Micro', range: '10K to 100K' },
  { id: 'nano', label: 'Nano', range: '1K to 10K' },
] as const;

/** The creator's tier: Nora's call, the researched follower count, or the niche's size band. */
function tierOf(creator: Creator, idea: CollabWithCreators): string | null {
  const own = (creator.tier ?? creator.reach?.tier ?? '').toLowerCase();
  if (own) return own === 'mega' ? 'macro' : own;
  const band = idea.follower_range.toLowerCase();
  const top = Number(/(\d+(?:\.\d+)?)\s*([km])\b(?!.*\d\s*[km]\b)/.exec(band)?.[1] ?? 0) * (/m\b/.test(band) ? 1000 : 1);
  if (!top) return null;
  if (top <= 10) return 'nano';
  if (top <= 100) return 'micro';
  if (top <= 500) return 'mid';
  return 'macro';
}

function nicheName(idea: CollabWithCreators): string {
  const name = plain(idea.niche || idea.archetype);
  const words = name.split(/\s+/);
  return words.length > 5 ? `${words.slice(0, 4).join(' ')}…` : name;
}

function host(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

function CreatorPhoto({ creator, size = 56 }: { creator: Creator; size?: number }) {
  const [broken, setBroken] = useState(false);
  const style = { width: size, height: size };
  if (!creator.photo || broken) {
    return (
      <span style={style} className="flex shrink-0 items-center justify-center rounded-full bg-ink-black text-[15px] font-semibold text-paper-white">
        {creator.name
          .split(/\s+/)
          .map((w) => w[0])
          .join('')
          .slice(0, 2)
          .toUpperCase()}
      </span>
    );
  }
  return (
    <img
      src={postUrls.creatorPhoto(creator.handle)}
      alt=""
      style={style}
      onError={() => setBroken(true)}
      className="shrink-0 rounded-full object-cover shadow-hairline"
    />
  );
}

function TierBadge({ tier }: { tier: string | null }) {
  if (!tier) return null;
  const label = tier === 'mid' ? 'Mid-tier' : tier[0].toUpperCase() + tier.slice(1);
  return <span className="rounded-full bg-signal-blue/10 px-2 py-0.5 text-[11px] font-semibold text-signal-blue">{label}</span>;
}

// ------------------------------------------------------------- the detail

function Sourced({ items, empty }: { items: SourcedItem[]; empty: string }) {
  if (!items.length) return <p className="text-[13px] italic text-smoke">{empty}</p>;
  return (
    <ul className="flex flex-col gap-1">
      {items.map((item) => (
        <li key={item.url + (item.summary ?? '')} className="text-[13px] leading-[1.4] text-graphite">
          {item.brand ? <span className="font-semibold text-ink-black">{item.brand}: </span> : null}
          {plain(item.summary)}
          {item.date ? <span className="text-smoke"> ({item.date})</span> : null}{' '}
          <a href={item.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-smoke underline hover:text-ink-black">
            {host(item.url)} <ExternalLink size={10} aria-hidden="true" />
          </a>
        </li>
      ))}
    </ul>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[12px] font-semibold text-smoke">{label}</span>
      <div className="text-[14px] leading-[1.45] text-graphite">{children}</div>
    </div>
  );
}

function CompetitorBadge({ creator }: { creator: Creator }) {
  const status = creator.dossier?.competitor_status;
  const style =
    status === 'worked_with_competitor'
      ? 'bg-[#f6e3e0] text-[#8a2a1c]'
      : status === 'none_found'
        ? 'bg-[#e3efe2] text-[#2f5d2b]'
        : 'bg-ink-black/5 text-smoke';
  const label =
    status === 'worked_with_competitor'
      ? `Worked with ${creator.dossier!.competitor_work.map((c) => c.brand).join(', ')}`
      : status === 'none_found'
        ? 'No competitor work found'
        : 'Competitors not checked yet';
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-semibold', style)}>
      {status === 'worked_with_competitor' ? <AlertTriangle size={12} aria-hidden="true" /> : null}
      {label}
    </span>
  );
}

function CreatorDetail({ creator, idea, onClose }: { creator: Creator; idea: CollabWithCreators; onClose: () => void }) {
  const research = useCreatorDossier();
  const dossier = creator.dossier;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex justify-end bg-[rgba(18,12,7,0.55)] backdrop-blur-[2px]"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
      data-lenis-prevent
    >
      <aside role="dialog" aria-modal="true" aria-label={creator.name} className="force-light flex h-full w-full max-w-[520px] flex-col overflow-y-auto bg-paper-white p-6 shadow-2xl [overflow-wrap:anywhere]">
        <div className="flex items-start gap-4">
          <CreatorPhoto creator={creator} size={72} />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="text-[20px] font-semibold text-ink-black">{plain(creator.name)}</span>
            <a href={creator.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[14px] text-signal-blue hover:underline">
              @{creator.handle} <ExternalLink size={12} aria-hidden="true" />
            </a>
            <span className="flex flex-wrap items-center gap-1.5 pt-1">
              <TierBadge tier={tierOf(creator, idea)} />
              {creator.verified ? (
                <span className="inline-flex items-center gap-1 text-[12px] text-[#2f5d2b]">
                  <ShieldCheck size={13} aria-hidden="true" /> Confirmed by {creator.verified_by ?? 'Instagram'}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-[12px] text-[#7a5a12]">
                  <CircleHelp size={13} aria-hidden="true" /> Not confirmed yet
                </span>
              )}
            </span>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-full p-2 text-ink-black hover:bg-ash-mist">
            <X size={20} />
          </button>
        </div>

        <div className="mt-5 flex flex-col gap-4">
          <Fact label="Why them">{plain(creator.why) || '—'}</Fact>
          <Fact label="In the niche">{nicheName(idea)}</Fact>
          {dossier ? (
            <>
              <Fact label="What they make">{plain(dossier.video_format ?? dossier.what_they_do) || '—'}</Fact>
              <Fact label="Who follows them">{plain(dossier.audience) || '—'}</Fact>
              <Fact label="Competitor check">
                <div className="flex flex-col gap-1.5">
                  <CompetitorBadge creator={creator} />
                  {dossier.competitor_work.length ? (
                    <Sourced items={dossier.competitor_work} empty="" />
                  ) : (
                    <span className="text-[13px] text-smoke">
                      Nothing found in a web search ({dossier.sources_checked} sources). Checked: {dossier.competitors_checked.join(', ') || '—'}.
                    </span>
                  )}
                </div>
              </Fact>
              <Fact label="Recent posts">
                <Sourced items={dossier.recent_posts.slice(0, 3)} empty="None found in the search." />
              </Fact>
              <Fact label="Brand work">
                <Sourced items={dossier.campaigns} empty="No sponsored work found in the search." />
              </Fact>
              <span className="text-[12px] italic text-smoke">
                From a web search on {new Date(dossier.checked_at).toLocaleDateString()}. Every item links to its page.
              </span>
            </>
          ) : (
            <p className="text-[14px] text-graphite">
              Not researched yet. Research finds what they make, who follows them, recent posts, brand deals and any work for your competitors.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => research.mutate({ ideaId: idea.id, handle: creator.handle })}
              disabled={research.isPending}
              className="inline-flex items-center gap-1.5 rounded-full bg-ink-black px-4 py-2 text-[13px] font-semibold text-paper-white disabled:opacity-50"
            >
              {research.isPending ? <Loader2 size={13} className="animate-spin" /> : <Search size={13} aria-hidden="true" />}
              {research.isPending ? 'Searching…' : dossier ? 'Research again' : 'Research this creator'}
            </button>
            <span className="text-[12px] text-smoke">Uses a little AI credit.</span>
          </div>
          {research.error ? <span className="text-[13px] text-signal-blue">{research.error.message}</span> : null}
        </div>
      </aside>
    </div>,
    document.body,
  );
}

// ------------------------------------------------------------------ cards

function CreatorCard({ creator, idea, onOpen }: { creator: Creator; idea: CollabWithCreators; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex min-w-0 flex-col items-start gap-2 rounded-[12px] border border-ink-black/10 bg-paper-white p-3.5 text-left transition-colors hover:border-ink-black/30 [overflow-wrap:anywhere]"
    >
      <div className="flex w-full items-center gap-3">
        <CreatorPhoto creator={creator} size={48} />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-[15px] font-semibold text-ink-black">{plain(creator.name)}</span>
          <span className="truncate text-[13px] text-smoke">@{creator.handle}</span>
        </div>
      </div>
      <TierBadge tier={tierOf(creator, idea)} />
      <span className="line-clamp-2 text-[13px] leading-[1.4] text-graphite">{plain(creator.why)}</span>
      {creator.dossier?.competitor_status === 'worked_with_competitor' ? (
        <span className="inline-flex items-center gap-1 text-[12px] font-semibold text-[#8a2a1c]">
          <AlertTriangle size={12} aria-hidden="true" /> Competitor deal
        </span>
      ) : null}
    </button>
  );
}

function NicheCard({ idea, tier, onOpen }: { idea: CollabWithCreators; tier: string; onOpen: (c: Creator) => void }) {
  const creators = (idea.creators ?? []).filter((c) => tier === 'all' || tierOf(c, idea) === tier).slice(0, 3);
  const summary = plain(idea.summary) || plain(idea.why).split(/(?<=[.!?])\s/).slice(0, 2).join(' ');
  return (
    <article className="flex min-w-0 flex-col gap-4 rounded-[14px] bg-paper-white p-5 shadow-hairline [overflow-wrap:anywhere]">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-display text-[24px] leading-[1.15] text-ink-black">{nicheName(idea)}</h3>
        <span className="flex flex-wrap gap-1.5 text-[12px]">
          {idea.platform ? <span className="rounded-[6px] bg-ink-black/5 px-2 py-0.5 font-medium text-graphite">{idea.platform}</span> : null}
          {idea.tier_job ? <span className="rounded-[6px] bg-ink-black/5 px-2 py-0.5 font-medium text-graphite">Job: {plain(idea.tier_job)}</span> : null}
        </span>
      </div>
      {summary ? <p className="text-[15px] leading-[1.5] text-graphite">{summary}</p> : null}
      {idea.relevance || idea.resonance ? (
        <dl className="grid grid-cols-1 gap-2 rounded-[10px] bg-ash-mist/70 px-4 py-3 text-[13px] sm:grid-cols-2">
          {idea.relevance ? (
            <div>
              <dt className="font-semibold text-ink-black">Relevance</dt>
              <dd className="text-graphite">{plain(idea.relevance)}</dd>
            </div>
          ) : null}
          {idea.resonance ? (
            <div>
              <dt className="font-semibold text-ink-black">Resonance</dt>
              <dd className="text-graphite">{plain(idea.resonance)}</dd>
            </div>
          ) : null}
        </dl>
      ) : null}
      {idea.persona_names.length ? (
        <p className="flex flex-wrap items-center gap-1 text-[13px] text-graphite">
          <Users size={13} className="text-smoke" aria-hidden="true" />
          Reaches{' '}
          {idea.persona_names.map((name, i) => (
            <span key={name}>
              {idea.persona_ids[i] ? (
                <Link to={`/personas/${idea.persona_ids[i]}`} className="font-medium text-signal-blue hover:underline">
                  {name.split(' ')[0]}
                </Link>
              ) : (
                name
              )}
              {i < idea.persona_names.length - 1 ? ',' : ''}
            </span>
          ))}
        </p>
      ) : null}
      {creators.length ? (
        <div className="flex flex-col gap-2">
          <span className="text-[12px] font-semibold text-smoke">Top creators in this niche</span>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {creators.map((c) => (
              <CreatorCard key={c.handle} creator={c} idea={idea} onOpen={() => onOpen(c)} />
            ))}
          </div>
        </div>
      ) : (
        <p className="text-[13px] italic text-smoke">{tier === 'all' ? 'No named creators yet.' : 'No creators at this tier in this niche.'}</p>
      )}
    </article>
  );
}

// ----------------------------------------------------------------- budget

function BudgetPlanner() {
  const [draft, setDraft] = useState('');
  const [budget, setBudget] = useState<number | null>(null);
  const plan = useCollabPlan(budget).data;
  function submit(event: FormEvent) {
    event.preventDefault();
    const value = Number(draft.replace(/[^0-9.]/g, ''));
    setBudget(value > 0 ? Math.round(value) : null);
  }
  return (
    <section className="flex flex-col gap-4 rounded-[14px] bg-paper-white p-5 shadow-hairline">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h3 className="font-display text-[22px] text-ink-black">
            {plan?.default ? 'A starting roster' : `Your ${plan?.total_label ?? ''} plan`}
          </h3>
          <p className="max-w-[560px] text-[14px] text-graphite">
            {plan?.default
              ? 'No budget yet, so here’s the mix we’d start with. Put in a budget and it re-splits across the tiers.'
              : 'Split across the tiers that make sense at this budget.'}
          </p>
        </div>
        <form onSubmit={submit} className="flex items-center gap-2">
          <label className="flex items-center gap-1 rounded-[10px] border border-ink-black/15 px-3 py-2">
            <span className="text-[15px] text-smoke">$</span>
            <input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              inputMode="numeric"
              placeholder="Your budget, e.g. 50,000"
              aria-label="Budget in dollars"
              className="w-[190px] bg-transparent text-[15px] text-ink-black outline-none placeholder:text-smoke"
            />
          </label>
          <button type="submit" className="rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-semibold text-paper-white">
            Plan it
          </button>
          {budget ? (
            <button type="button" onClick={() => { setBudget(null); setDraft(''); }} className="text-[13px] text-smoke underline">
              Reset
            </button>
          ) : null}
        </form>
      </div>
      {plan ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1.4fr_1fr]">
          <table className="w-full text-left text-[14px]">
            <thead className="text-[12px] text-smoke">
              <tr className="border-b border-ink-black/10">
                <th className="py-2 font-medium">Line</th>
                <th className="py-2 font-medium">Math</th>
                <th className="py-2 text-right font-medium">Cost</th>
              </tr>
            </thead>
            <tbody>
              {plan.lines.map((line) => (
                <tr key={line.line} className="border-b border-ink-black/5 align-top">
                  <td className="py-2 pr-3">
                    <span className="font-medium text-ink-black">{line.line}</span>
                    {line.job ? <span className="block text-[12px] leading-[1.35] text-smoke">{line.job}</span> : null}
                  </td>
                  <td className="py-2 pr-3 text-graphite">{line.math}</td>
                  <td className="py-2 text-right text-ink-black tabular-nums">{line.cost_label}</td>
                </tr>
              ))}
              <tr>
                <td className="pt-2 font-semibold text-ink-black">Total</td>
                <td />
                <td className="pt-2 text-right font-semibold text-ink-black tabular-nums">{plan.total_label}</td>
              </tr>
            </tbody>
          </table>
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-0.5 rounded-[10px] bg-ash-mist/70 px-4 py-3">
              <span className="text-[12px] font-semibold text-smoke">Estimated organic reach</span>
              <span className="text-[26px] font-semibold text-ink-black tabular-nums">≈ {plan.reach.toLocaleString()}</span>
              <span className="text-[12px] text-smoke">{plan.reach_note}</span>
            </div>
            <p className="text-[12px] text-smoke">{plan.note} Rates are benchmark ranges per Instagram post: {plan.tiers.map((t) => `${t.tier} ${t.band}`).join(', ')}.</p>
          </div>
        </div>
      ) : null}
    </section>
  );
}

// ------------------------------------------------------------------- page

/** "Creators to work with": niches, the top creators in each, tiers and a budget plan. */
export function Collabs() {
  const collabs = useCollabs();
  const draft = useDraftCollabs();
  const photos = useCreatorPhotos();
  const [tier, setTier] = useState<string>('all');
  const [open, setOpen] = useState<{ creator: Creator; idea: CollabWithCreators } | null>(null);
  const ideas: CollabWithCreators[] = collabs.error ? [] : (collabs.data?.ideas ?? []);
  const asked = useRef(false);
  const missingPhotos = ideas.some((i) => (i.creators ?? []).some((c) => !c.photo));

  // Creators without a photo: look on their own public pages once (free).
  useEffect(() => {
    if (missingPhotos && !asked.current) {
      asked.current = true;
      photos.mutate();
    }
  }, [missingPhotos, photos]);

  const current = open
    ? { idea: ideas.find((i) => i.id === open.idea.id) ?? open.idea, creator: open.creator }
    : null;
  const fresh = current?.idea.creators?.find((c) => c.handle === current.creator.handle) ?? current?.creator;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => draft.mutate()}
          disabled={draft.isPending}
          className="inline-flex items-center gap-2 rounded-[9px] bg-ink-black px-4 py-2.5 text-[14px] font-medium text-paper-white hover:bg-signal-blue disabled:opacity-50"
        >
          {draft.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
          {ideas.length ? 'Suggest again' : 'Suggest creators'}
        </button>
        <span className="text-[13px] text-smoke">
          {draft.isPending ? 'Nora is thinking about creators…' : 'Uses a little AI credit. Follower counts aren’t shown; open a creator to research them.'}
        </span>
        {draft.error ? <span className="text-[14px] text-signal-blue">{draft.error.message}</span> : null}
      </div>

      {collabs.isLoading ? null : ideas.length === 0 ? (
        <p className="text-[16px] italic text-smoke">No creator ideas yet. Nora will suggest a few niches and the top creators in each.</p>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by tier">
              {[{ id: 'all', label: 'All', range: '' }, ...TIERS].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  aria-pressed={tier === t.id}
                  title={t.range ? `${t.label}: ${t.range} followers` : 'Every tier'}
                  onClick={() => setTier(t.id)}
                  className={cn(
                    'rounded-full px-4 py-1.5 text-[14px] transition-colors',
                    tier === t.id ? 'bg-ink-black text-paper-white' : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
                  )}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <p className="text-[12px] text-smoke">
              Nano 1K to 10K followers, micro 10K to 100K, mid 100K to 500K, macro 500K and up.
            </p>
          </div>
          <div className="flex flex-col gap-5">
            {ideas.map((idea) => (
              <NicheCard key={idea.id} idea={idea} tier={tier} onOpen={(creator) => setOpen({ creator, idea })} />
            ))}
          </div>
        </>
      )}

      <BudgetPlanner />

      {current && fresh ? <CreatorDetail creator={fresh} idea={current.idea} onClose={() => setOpen(null)} /> : null}
    </div>
  );
}
