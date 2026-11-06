// Nora's creator collaborations: the kind of creator worth working with, who
// they reach and why, and real named creators of that kind. A creator is
// confirmed by their Instagram profile card or by a web search; "Research"
// builds a dossier (what they do, audience, reach, recent posts, campaigns,
// work for competitors) where every item links to the page it came from.

import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, BadgeCheck, CircleHelp, ExternalLink, Loader2, Search, ShieldCheck, Users } from 'lucide-react';
import { cn } from '../lib/cn';
import {
  postUrls,
  useCreatorDossier,
  type CollabWithCreators,
  type Creator,
  type SourcedItem,
} from '../lib/nora';
import { useCollabs, useDraftCollabs } from '../lib/queries';

const CITE_RE = /\s*\[E:\s*([A-Za-z0-9_]+)\]/g;

function Chip({ children }: { children: string }) {
  return (
    <span className="rounded-[6px] bg-ink-black/5 px-2 py-0.5 text-[12px] font-medium text-graphite">
      {children}
    </span>
  );
}

function CreatorPhoto({ creator }: { creator: Creator }) {
  const [broken, setBroken] = useState(false);
  if (!creator.photo || broken) {
    return (
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-ink-black text-[15px] font-semibold text-paper-white">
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
      onError={() => setBroken(true)}
      className="h-12 w-12 shrink-0 rounded-full object-cover shadow-hairline"
    />
  );
}

function host(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

function Sourced({ items, empty }: { items: SourcedItem[]; empty: string }) {
  if (!items.length) return <p className="text-[13px] italic text-smoke">{empty}</p>;
  return (
    <ul className="flex flex-col gap-1">
      {items.map((item) => (
        <li key={item.url + (item.summary ?? '')} className="text-[13px] leading-[1.4] text-graphite">
          {item.brand ? <span className="font-semibold text-ink-black">{item.brand}: </span> : null}
          {item.summary}
          {item.date ? <span className="text-smoke"> ({item.date})</span> : null}{' '}
          <a href={item.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-smoke underline hover:text-ink-black">
            {host(item.url)} <ExternalLink size={10} aria-hidden="true" />
          </a>
        </li>
      ))}
    </ul>
  );
}

function Stat({ label, value, note, warn }: { label: string; value: string; note?: string; warn?: boolean }) {
  return (
    <div className="flex min-w-[96px] flex-col gap-0.5">
      <span className="text-[11px] font-semibold tracking-[0.05em] text-smoke uppercase">{label}</span>
      <span className={cn('text-[18px] font-semibold tabular-nums', warn ? 'text-[#8a2a1c]' : 'text-ink-black')}>{value}</span>
      {note ? <span className="text-[11px] leading-[1.3] text-smoke">{note}</span> : null}
    </div>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[11px] font-semibold tracking-[0.05em] text-smoke uppercase">{label}</span>
      <div className="text-[13px] leading-[1.45] text-graphite">{children}</div>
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

const PLATFORM_SHORT: Record<string, string> = { instagram: 'IG', tiktok: 'TikTok', youtube: 'YouTube' };

function eyebrow(creator: Creator): string {
  const tier = creator.reach?.tier;
  const platforms = (creator.dossier?.platforms ?? ['Instagram']).map(
    (p) => PLATFORM_SHORT[p.toLowerCase()] ?? p,
  );
  return [tier ? `${tier}${tier === 'mid' ? '-tier' : ''}` : 'Tier —', platforms.join(' + ')].join(' · ').toUpperCase();
}

function CreatorRow({ creator, ideaId }: { creator: Creator; ideaId: string }) {
  const research = useCreatorDossier();
  const dossier = creator.dossier;
  const reach = creator.reach;
  const er = dossier?.engagement;
  const conflicts = dossier?.competitor_work ?? [];
  return (
    <div className="flex flex-col gap-3 rounded-[12px] border border-ink-black/10 p-4">
      <div className="flex items-start gap-3">
        <CreatorPhoto creator={creator} />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-[11px] font-semibold tracking-[0.08em] text-signal-blue">{eyebrow(creator)}</span>
          <span className="flex flex-wrap items-baseline gap-x-2 text-[16px] font-semibold text-ink-black">
            <a href={creator.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 hover:underline">
              @{creator.handle} <ExternalLink size={11} aria-hidden="true" />
            </a>
            <span className="text-[14px] font-normal text-graphite">{creator.name}</span>
            <span className="text-[13px] font-normal text-smoke">{dossier?.location ?? '—'}</span>
          </span>
          <span className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {creator.verified ? (
              <span className="inline-flex items-center gap-1 text-[12px] text-[#2f5d2b]">
                <ShieldCheck size={13} aria-hidden="true" /> Confirmed by {creator.verified_by ?? 'Instagram'}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-[12px] text-[#7a5a12]" title="Nora named this account from what she knows; research it to confirm.">
                <CircleHelp size={13} aria-hidden="true" /> Not confirmed yet
              </span>
            )}
            <CompetitorBadge creator={creator} />
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-x-6 gap-y-3 rounded-[10px] bg-ash-mist/70 px-4 py-3">
        <Stat label="Followers" value={reach ? reach.followers.toLocaleString() : creator.followers ?? '—'} />
        <Stat
          label="ER"
          value={er?.rate != null ? `${er.rate}%` : '—'}
          note={er?.rate != null ? (er.below_floor ? 'below the 3% floor' : `over ${er.posts} posts`) : 'needs post data'}
          warn={er?.below_floor}
        />
        <Stat label="Posts / week" value={dossier?.posts_per_week != null ? String(dossier.posts_per_week) : '—'} />
        <Stat label="Est. cost / post" value={reach?.cost_per_post ?? '—'} note={reach?.cost_per_post ? 'industry benchmark' : undefined} />
        <Stat label="Organic reach / post" value={reach ? `≈ ${reach.estimated_reach.toLocaleString()}` : '—'} note={reach ? 'followers × 25%' : undefined} />
      </div>

      {creator.why ? <p className="text-[13px] leading-[1.45] text-graphite"><span className="font-semibold text-ink-black">Why: </span>{creator.why}</p> : null}

      {dossier ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Fact label="Focus">{dossier.video_format ?? dossier.what_they_do ?? '—'}</Fact>
          <Fact label="Audience">{dossier.audience ?? '—'}</Fact>
          <div className="sm:col-span-2">
            <Fact label="Conflicts">
              {conflicts.length ? (
                <ul className="flex flex-col gap-1">
                  {conflicts.map((c) => (
                    <li key={c.url + c.brand} className="text-[13px] text-graphite">
                      <span className="font-semibold text-[#8a2a1c]">Past {c.brand} deal</span>
                      {c.exclusivity ? `, ${c.exclusivity}` : ''}
                      {c.summary ? `: ${c.summary}` : ''}{' '}
                      <a href={c.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-smoke underline hover:text-ink-black">
                        {host(c.url)} <ExternalLink size={10} aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[13px] text-graphite">
                  None found in a web search ({dossier.sources_checked} sources checked).
                </p>
              )}
              {dossier.competitors_checked.length ? (
                <p className="mt-1 text-[12px] text-smoke">Checked for: {dossier.competitors_checked.join(', ')}.</p>
              ) : null}
            </Fact>
          </div>
          <div className="sm:col-span-2">
            <Fact label="Recent posts">
              <Sourced items={dossier.recent_posts.slice(0, 3)} empty="No recent posts found in the search." />
            </Fact>
          </div>
          <div className="sm:col-span-2">
            <Fact label="Brand campaigns">
              <Sourced items={dossier.campaigns} empty="No sponsored campaigns found in the search." />
            </Fact>
          </div>
          {er?.formula || reach ? (
            <div className="flex flex-col gap-0.5 text-[11px] text-smoke sm:col-span-2">
              {er?.formula ? <span>ER = {er.formula}</span> : null}
              {reach ? <span>Reach = {reach.formula}. {reach.basis}</span> : null}
              {reach?.cost_per_post ? <span>Cost: {reach.cost_basis}</span> : null}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] italic text-smoke">
          {dossier
            ? `Data: web search, ${new Date(dossier.checked_at).toLocaleDateString()}${reach?.source_url ? `; followers from ${host(reach.source_url)}` : ''}. Every post, deal and conflict links to its page.`
            : creator.verified_by === 'instagram profile page'
              ? 'Data: Instagram profile page.'
              : 'Data: not researched yet.'}
        </span>
        <span className="flex items-center gap-2">
          {research.error ? <span className="text-[13px] text-signal-blue">{research.error.message}</span> : null}
          <button
            type="button"
            onClick={() => research.mutate({ ideaId, handle: creator.handle })}
            disabled={research.isPending}
            className="inline-flex items-center gap-1.5 rounded-[9px] border border-ink-black/15 px-3 py-1.5 text-[13px] font-medium text-ink-black hover:border-ink-black/40 disabled:opacity-50"
          >
            {research.isPending ? <Loader2 size={13} className="animate-spin" /> : <Search size={13} aria-hidden="true" />}
            {research.isPending ? 'Searching…' : dossier ? 'Research again' : 'Research this creator'} (uses AI credits)
          </button>
        </span>
      </div>
    </div>
  );
}

const TIER_ORDER = ['mega', 'macro', 'mid', 'micro', 'nano'];

/** The roster at a glance: how many creators per tier, and total organic reach per round. */
function Roster({ ideas }: { ideas: CollabWithCreators[] }) {
  const creators = ideas.flatMap((i) => i.creators ?? []);
  const sized = creators.filter((c) => c.reach);
  if (!creators.length) return null;
  const counts = TIER_ORDER.map((tier) => ({ tier, n: sized.filter((c) => c.reach!.tier === tier).length }));
  const total = sized.reduce((sum, c) => sum + c.reach!.estimated_reach, 0);
  return (
    <div className="grid grid-cols-1 gap-5 rounded-[14px] bg-paper-white p-5 shadow-hairline md:grid-cols-[1fr_1.2fr]">
      <div className="flex flex-col gap-1">
        <span className="text-[11px] font-semibold tracking-[0.05em] text-smoke uppercase">Roster</span>
        <span className="text-[28px] font-semibold text-ink-black tabular-nums">
          {total ? `≈ ${total.toLocaleString()}` : '—'}
        </span>
        <span className="text-[13px] text-graphite">
          organic reach if each researched creator posts once (followers × 25%, summed).
        </span>
        <span className="text-[12px] text-smoke">
          {sized.length} of {creators.length} creators sized; the rest need research.
        </span>
      </div>
      <ul className="flex flex-col items-center gap-1" aria-label="Creators by tier">
        {counts.map(({ tier, n }, i) => (
          <li key={tier} className="flex w-full items-center gap-3">
            <span className="w-14 text-right text-[12px] font-medium text-smoke uppercase">{tier}</span>
            <span className="flex flex-1 justify-center">
              <span
                className="flex h-6 items-center justify-center rounded-[4px] bg-signal-blue text-[12px] font-semibold text-paper-white"
                style={{ width: `${20 + i * 20}%`, opacity: n ? 1 : 0.15 }}
                title={`${n} ${tier}`}
              >
                {n || ''}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CollabCard({ idea }: { idea: CollabWithCreators }) {
  const cites = [...idea.why.matchAll(CITE_RE)].map((m) => m[1]);
  const why = idea.why.replace(CITE_RE, '').trim();
  return (
    <article className="flex flex-col gap-4 rounded-[14px] bg-paper-white p-5 shadow-hairline">
      <div className="flex flex-col gap-2">
        <h3 className="font-display text-[21px] leading-[1.2] text-ink-black">{idea.archetype}</h3>
        <div className="flex flex-wrap gap-1.5">
          {idea.platform ? <Chip>{idea.platform}</Chip> : null}
          {idea.follower_range ? <Chip>{`Suggested size: ${idea.follower_range}`}</Chip> : null}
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

      {idea.creators?.length ? (
        <div className="flex flex-col gap-2">
          <span className="inline-flex items-center gap-1 text-[12px] font-medium text-smoke">
            <BadgeCheck size={13} aria-hidden="true" /> Creators Nora suggests
          </span>
          {idea.creators.map((c) => (
            <CreatorRow key={c.handle} creator={c} ideaId={idea.id} />
          ))}
        </div>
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
  const ideas: CollabWithCreators[] = collabs.error ? [] : (collabs.data?.ideas ?? []);
  const named = ideas.some((idea) => idea.creators !== undefined);

  return (
    <div className="flex flex-col gap-5">
      <p className="max-w-[720px] text-[14px] text-smoke">
        Nora names real creators for each idea. A handle is marked confirmed once Instagram or a
        web search shows the account exists. “Research this creator” searches the web for what they
        do, who follows them, their reach, recent posts, paid campaigns and any work for your
        competitors; every item links to the page it came from.
        {ideas.length && !named ? ' These ideas are from before named creators; suggest again to get them.' : ''}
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
        <>
          <Roster ideas={ideas} />
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            {ideas.map((idea) => (
              <CollabCard key={idea.id} idea={idea} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
