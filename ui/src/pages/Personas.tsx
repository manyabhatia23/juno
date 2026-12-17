import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ChevronDown, Phone, X } from 'lucide-react';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Eyebrow,
  FilterPill,
  PageShell,
  PageTitle,
  PillButton,
  PrimingPill,
  SelectInput,
  Skeleton,
  StatusBadge,
  TextArea,
  TextInput,
  ValidityFrame,
} from '../components/ui';
import { cn } from '../lib/cn';
import {
  useArchetypes,
  useAudiences,
  useCreateAudience,
  useCustomers,
  useDeleteAudience,
  useDuplicateAudience,
  useExperiments,
  usePersona,
  usePersonaHistory,
  usePersonas,
  usePrimeStatus,
  useSetPanel,
  useStatus,
  useUpdateAudience,
} from '../lib/queries';
import { api } from '../lib/api';
import { AgoraDesk } from '../world/AgoraDesk';
import { AgoraSquare } from '../world/AgoraSquare';
import { PersonaFacts } from '../world/PersonaFacts';
import { PersonaPortrait } from '../world/PersonaPortrait';
import type {
  Archetype,
  Audience,
  Counted,
  CustomerQuery,
  CustomerRow,
  CustomerSort,
  HistoryEvent,
  PersonaHistory,
} from '../lib/api';

// The Customers hub has three levels. Archetypes are the segments with an
// aggregate sheet computed from their members. People are every synthetic
// customer: the interactive panel and the respondents built for experiments.
// Audiences are the sets experiments draw from: generated samples, saved
// hand-picked sets, and the read-only copy each run froze.
type View = 'archetypes' | 'people' | 'audiences';
const VIEWS: ReadonlyArray<{ key: View; label: string }> = [
  { key: 'archetypes', label: 'Archetypes' },
  { key: 'people', label: 'People' },
  { key: 'audiences', label: 'Audiences' },
];

// "Who" chips fold status and role into one row the way people think about
// it: everyone, the interactive panel, drafts waiting on the gate, respondents
// built for experiments, and the ones the gate turned away.
type Who = 'all' | 'panel' | 'draft' | 'respondents' | 'rejected';
const WHO: ReadonlyArray<{ key: Who; label: string }> = [
  { key: 'all', label: 'All' },
  { key: 'panel', label: 'In the panel' },
  { key: 'draft', label: 'Draft' },
  { key: 'respondents', label: 'Respondents' },
  { key: 'rejected', label: 'Rejected' },
];
const SORTS: ReadonlyArray<{ key: CustomerSort; label: string }> = [
  { key: 'name', label: 'Name' },
  { key: 'segment', label: 'Segment' },
  { key: 'age', label: 'Age' },
  { key: 'participation', label: 'Most active' },
  { key: 'newest', label: 'Newest' },
];
const PAGE = 48;

function whoToQuery(who: Who): Pick<CustomerQuery, 'status' | 'role'> {
  switch (who) {
    case 'panel':
      return { status: ['active'] };
    case 'draft':
      return { status: ['draft'] };
    case 'respondents':
      return { role: ['respondent'], status: ['sample', 'active'] };
    case 'rejected':
      return { status: ['rejected'] };
    default:
      return {};
  }
}

function metaLine(row: { occupation: string | null; age: number | null }): string | null {
  const parts: string[] = [];
  if (row.occupation) parts.push(row.occupation);
  if (typeof row.age === 'number') parts.push(String(row.age));
  return parts.length > 0 ? parts.join(', ') : null;
}

function formatMoney(value: number | null): string {
  if (value === null || Number.isNaN(value)) return 'n/a';
  return `$${Math.round(value).toLocaleString()}`;
}

function formatWhen(value: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function roleBadge(row: { role: string; status: string }): ReactNode {
  if (row.role === 'respondent') {
    return <Badge variant={row.status === 'active' ? 'blue-tint' : 'neutral'}>{row.status === 'active' ? 'Respondent, in the panel' : 'Respondent'}</Badge>;
  }
  return <StatusBadge status={row.status as never} />;
}

// --------------------------------------------------------------------- bars

// A ranked list with a quiet proportional bar. Ink only, with the single blue
// accent reserved for the one row the reader picked, so the chart never
// invents a second colour.
function Bars({ items, total, empty = 'Nothing recorded yet.' }: { items: Counted[]; total: number; empty?: string }) {
  if (!items.length) return <span className="text-[13px] text-smoke">{empty}</span>;
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((item) => (
        <li key={item.label} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-0.5">
          <span className="truncate text-[13px] leading-[1.3] text-ink-black" title={item.label}>
            {item.label.charAt(0).toUpperCase() + item.label.slice(1)}
          </span>
          <span className="text-[12px] tabular-nums text-smoke">
            {item.count}
            {total > 0 ? ` · ${Math.round((item.count / total) * 100)}%` : ''}
          </span>
          <span className="col-span-2 h-1 w-full rounded-full bg-ash-mist">
            <span className="block h-1 rounded-full bg-ink-black" style={{ width: `${(item.count / max) * 100}%` }} />
          </span>
        </li>
      ))}
    </ul>
  );
}

function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-col gap-0.5">
        <Eyebrow>{title}</Eyebrow>
        {hint ? <span className="text-[12px] leading-[1.4] text-smoke">{hint}</span> : null}
      </div>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- archetypes

function ArchetypeCard({ archetype, total, selected, onSelect }: { archetype: Archetype; total: number; selected: boolean; onSelect: () => void }) {
  const share = total > 0 ? archetype.size / total : 0;
  return (
    <Card
      radius={22}
      interactive
      role="button"
      tabIndex={0}
      aria-pressed={selected}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelect();
        }
      }}
      className={cn('flex flex-col gap-3', selected && 'shadow-glow')}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-[16px] font-semibold leading-[1.2] tracking-[-0.32px] text-ink-black">{archetype.name}</span>
          {archetype.description ? <span className="line-clamp-2 text-[13px] leading-[1.4] text-smoke">{archetype.description}</span> : null}
        </div>
        <span className="shrink-0 text-[26px] font-semibold tabular-nums leading-none text-ink-black">{archetype.size}</span>
      </div>
      <div className="flex flex-col gap-1">
        <span className="h-1.5 w-full rounded-full bg-ash-mist">
          <span className="block h-1.5 rounded-full bg-ink-black" style={{ width: `${share * 100}%` }} />
        </span>
        <span className="text-[12px] text-smoke">
          {Math.round(share * 100)}% of the synthetic audience
          {archetype.share !== null ? ` · research says about ${Math.round(archetype.share * 100)}%` : ''}
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Badge variant={archetype.in_panel > 0 ? 'blue-tint' : 'neutral'}>{archetype.in_panel} in the panel</Badge>
        <Badge variant="neutral">{archetype.respondents} respondents</Badge>
        {archetype.experiments.length ? <Badge variant="neutral">{archetype.experiments.length} experiment{archetype.experiments.length === 1 ? '' : 's'}</Badge> : null}
      </div>
    </Card>
  );
}

function ArchetypeSheet({ archetype, onSeePeople, onSaveAudience, saving }: { archetype: Archetype; onSeePeople: () => void; onSaveAudience: () => void; saving: boolean }) {
  const p = archetype.profile;
  const n = p.size;
  const sensitivity: Counted[] = [
    { label: 'High: hunts deals, waits for sales', count: p.buying.price_sensitivity.high },
    { label: 'Medium', count: p.buying.price_sensitivity.medium },
    { label: 'Low: buys on impulse or for the premium', count: p.buying.price_sensitivity.low },
  ].filter((i) => i.count > 0);
  const calibration: Counted[] = Object.entries(p.calibration).map(([label, count]) => ({ label, count: count ?? 0 }));
  return (
    <Card radius={26} className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <PageTitle as="h2" className="text-[26px]">{archetype.name}</PageTitle>
          {archetype.jtbd ? <span className="text-[14px] leading-[1.45] text-graphite">Job to be done: {archetype.jtbd}</span> : null}
          {archetype.share !== null ? (
            <span className="text-[12px] leading-[1.4] text-smoke">{archetype.share_note}</span>
          ) : null}
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <PillButton variant="ghost" onClick={onSeePeople}>See these people</PillButton>
          <PillButton variant="primary" onClick={onSaveAudience} disabled={saving || n === 0}>
            {saving ? 'Saving...' : 'Save as audience'}
          </PillButton>
        </div>
      </div>
      {n === 0 ? (
        <span className="text-[14px] text-smoke">No synthetic people belong to this segment yet.</span>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <div className="flex flex-col gap-1"><Eyebrow>People</Eyebrow><span className="text-[26px] font-semibold tabular-nums text-ink-black">{n}</span></div>
            <div className="flex flex-col gap-1"><Eyebrow>Median age</Eyebrow><span className="text-[26px] font-semibold tabular-nums text-ink-black">{p.demographics.age.median ?? 'n/a'}</span><span className="text-[12px] text-smoke">{p.demographics.age.n} of {n} state an age</span></div>
            <div className="flex flex-col gap-1"><Eyebrow>Median income</Eyebrow><span className="text-[26px] font-semibold tabular-nums text-ink-black">{formatMoney(p.demographics.income.median)}</span><span className="text-[12px] text-smoke">{p.demographics.income.n} of {n} state one</span></div>
            <div className="flex flex-col gap-1"><Eyebrow>Calibration</Eyebrow><span className="text-[26px] font-semibold tabular-nums text-ink-black">{p.calibration.passed ?? 0}</span><span className="text-[12px] text-smoke">passed a gate</span></div>
          </div>
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            <Section title="Age bands"><Bars items={p.demographics.age.bands} total={p.demographics.age.n} /></Section>
            <Section title="Gender"><Bars items={p.demographics.gender} total={n} /></Section>
            <Section title="Where they live" hint="The broadest place each profile names."><Bars items={p.demographics.regions} total={n} /></Section>
            <Section title="Education"><Bars items={p.demographics.education} total={n} /></Section>
            <Section title="Occupations"><Bars items={p.demographics.occupations} total={n} /></Section>
            <Section title="Traits"><Bars items={p.psychographics.traits} total={n} /></Section>
            <Section title="Motivations" hint="Words most people use when they say what drives them."><Bars items={p.psychographics.motivations} total={n} /></Section>
            <Section title="Barriers" hint="Words most people use when they say what holds them back."><Bars items={p.psychographics.barriers} total={n} /></Section>
            <Section title="Price sensitivity" hint={p.buying.price_sensitivity.note}><Bars items={sensitivity} total={n} /></Section>
            <Section title="How they decide"><Bars items={p.buying.decision_styles} total={n} /></Section>
            <Section title="What triggers a purchase"><Bars items={p.buying.triggers} total={n} /></Section>
            <Section title="Media diet"><Bars items={p.media.channels} total={n} /></Section>
            <Section title="Brands they already like"><Bars items={p.media.favorite_brands} total={n} /></Section>
            <Section title="Likes"><Bars items={p.preferences.likes} total={n} /></Section>
            <Section title="Dislikes"><Bars items={p.preferences.dislikes} total={n} /></Section>
            <Section title="Goals"><Bars items={p.psychographics.goals} total={n} /></Section>
            <Section title="Pains"><Bars items={p.psychographics.pains} total={n} /></Section>
            <Section title="Calibration"><Bars items={calibration} total={n} /></Section>
          </div>
        </>
      )}
    </Card>
  );
}

function ArchetypesView({ onSeePeople }: { onSeePeople: (segmentId: string) => void }) {
  const archetypes = useArchetypes();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get('segment');
  const create = useCreateAudience();
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const total = useMemo(() => archetypes.data?.reduce((s, a) => s + a.size, 0) ?? 0, [archetypes.data]);
  const selected = archetypes.data?.find((a) => a.id === selectedId) ?? null;

  function select(id: string) {
    const next = new URLSearchParams(params);
    if (next.get('segment') === id) next.delete('segment');
    else next.set('segment', id);
    setParams(next, { replace: true });
  }

  async function saveAudience(archetype: Archetype) {
    setSaving(true);
    setSaved(null);
    try {
      const ids: string[] = [];
      for (let offset = 0; offset < archetype.size; offset += 200) {
        const page = await api.listCustomers({ segment_id: [archetype.id], status: ['active', 'draft', 'sample'], limit: 200, offset });
        ids.push(...page.items.map((r) => r.id));
        if (page.items.length < 200) break;
      }
      await create.mutateAsync({ label: archetype.name, description: `Everyone in the ${archetype.name} segment when this was saved.`, persona_ids: ids });
      setSaved(`Saved "${archetype.name}" as an audience of ${ids.length}. Find it under Audiences.`);
    } catch (error) {
      setSaved(error instanceof Error ? error.message : 'The audience could not be saved.');
    } finally {
      setSaving(false);
    }
  }

  if (archetypes.isLoading) return <Skeleton className="h-48 w-full" radius={22} />;
  if (archetypes.isError) return <ErrorState message="Segments could not be loaded." onRetry={() => void archetypes.refetch()} />;
  if (!archetypes.data?.length) {
    return <EmptyState title="No segments yet" body="Segments appear once the research has found who the customers are. Build a sample or prime the panel to fill them." />;
  }
  return (
    <div className="flex flex-col gap-5">
      <p className="text-[13px] leading-[1.45] text-graphite">
        Each archetype is a segment from the research, described by the synthetic people built into it. Shares are of the synthetic audience Juno built, not of the real market.
      </p>
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {archetypes.data.map((a) => (
          <ArchetypeCard key={a.id} archetype={a} total={total} selected={a.id === selectedId} onSelect={() => select(a.id)} />
        ))}
      </div>
      {saved ? <span className="text-[13px] text-graphite">{saved}</span> : null}
      {selected ? (
        <ArchetypeSheet archetype={selected} onSeePeople={() => onSeePeople(selected.id)} onSaveAudience={() => void saveAudience(selected)} saving={saving} />
      ) : null}
    </div>
  );
}

// -------------------------------------------------------------------- people

// Panel people and promoted respondents are click targets with the quiet
// "Interview" link and a call button. Respondents who are not in the panel
// open the same quick look, where "Add to interactive panel" lives. Rejected
// people get no affordance at all, so the gate story is never contradicted.
function PersonaCard({ row, onOpen }: { row: CustomerRow; onOpen: () => void }) {
  const navigate = useNavigate();
  const meta = metaLine(row);
  const rejected = row.status === 'rejected';
  // Only people in the interactive panel (active) or still in draft can be
  // interviewed; respondents wait until they are added to the panel.
  const interactive = row.status === 'active' || row.status === 'draft';
  const profile = usePersona(row.id).data?.profile;
  const took = row.participation_total;

  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <PersonaPortrait persona={{ ...row, profile }} size={56} />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-[16px] font-semibold leading-[1.2] tracking-[-0.32px] text-ink-black">{row.name}</span>
          {meta ? <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">{meta}</span> : null}
          {row.segment_name ? <span className="text-[12px] leading-[1.3] text-smoke">{row.segment_name}</span> : null}
        </div>
        {roleBadge(row)}
      </div>
      <PersonaFacts profile={profile} />
      {took > 0 ? (
        <span className="text-[12px] text-smoke">
          Took part in {took} {took === 1 ? 'activity' : 'activities'}
        </span>
      ) : null}
    </>
  );

  if (rejected) {
    return (
      <Card radius={22} className="flex flex-col gap-4 opacity-60">
        {body}
      </Card>
    );
  }

  return (
    <Card
      radius={22}
      interactive
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          onOpen();
        }
      }}
      className="flex flex-col gap-4"
    >
      {body}
      <div className="mt-auto flex items-center justify-between pt-2">
        {interactive ? (
          <button
            type="button"
            className="text-[14px] font-medium tracking-[-0.28px] text-signal-blue"
            onClick={(event) => {
              event.stopPropagation();
              navigate(`/personas/${row.id}`);
            }}
            onKeyDown={(event) => event.stopPropagation()}
          >
            Interview {'→'}
          </button>
        ) : (
          <span className="text-[14px] font-medium tracking-[-0.28px] text-signal-blue">Quick look {'→'}</span>
        )}
        {row.in_panel ? (
          <button
            type="button"
            aria-label={`Call ${row.name}`}
            title={`Call ${row.name}`}
            onClick={(event) => {
              event.stopPropagation();
              navigate(`/personas/${row.id}?call=1`);
            }}
            onKeyDown={(event) => event.stopPropagation()}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-ink-black hover:bg-signal-blue text-paper-white shadow-button "
          >
            <Phone size={15} aria-hidden="true" />
          </button>
        ) : (
          <span className="text-[12px] text-smoke">{interactive ? 'Not in the square' : 'Not in the panel yet'}</span>
        )}
      </div>
    </Card>
  );
}

function CardGridSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <Skeleton key={i} className="h-52 w-full" radius={22} />
      ))}
    </div>
  );
}

function Chips({ label, options, picked, onToggle }: { label: string; options: { key: string; label: string; count?: number }[]; picked: string[]; onToggle: (key: string) => void }) {
  if (!options.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Eyebrow className="mr-1">{label}</Eyebrow>
      {options.map((o) => (
        <FilterPill key={o.key} selected={picked.includes(o.key)} onClick={() => onToggle(o.key)}>
          {o.label}
          {typeof o.count === 'number' ? <span className="ml-1.5 tabular-nums opacity-60">{o.count}</span> : null}
        </FilterPill>
      ))}
    </div>
  );
}

// What one person did, newest first. Shown for the reader only: the server
// never puts any of it into a respondent's prompt.
export function HistoryList({ history, compact = false }: { history: PersonaHistory | undefined; compact?: boolean }) {
  const navigate = useNavigate();
  if (!history) return <Skeleton className="h-16 w-full" radius={22} />;
  if (!history.events.length && !history.audiences.length) {
    return <span className="text-[13px] text-smoke">Has not taken part in anything yet.</span>;
  }
  const label = (e: HistoryEvent) => (e.kind === 'experiment' ? 'Experiment' : e.kind === 'study' ? 'Study' : e.kind === 'panel' ? 'Panel' : 'Quick test');
  return (
    <div className="flex flex-col gap-3">
      {history.events.length ? (
        <ul className="flex flex-col gap-2">
          {history.events.map((e) => (
            <li key={`${e.kind}-${e.id}`} className="flex flex-col gap-1 rounded-[14px] bg-ash-mist p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 flex-col">
                  <button type="button" className="truncate text-left text-[14px] font-medium text-ink-black hover:text-signal-blue" onClick={() => navigate(e.link)} title={e.title}>
                    {e.title}
                  </button>
                  <span className="text-[12px] text-smoke">{label(e)} · {e.subtitle}{e.at ? ` · ${formatWhen(e.at)}` : ''}</span>
                </div>
              </div>
              {!compact && e.answers?.length ? (
                <ul className="flex flex-col gap-1 pt-1">
                  {e.answers.map((a) => (
                    <li key={a.variant} className="text-[12px] leading-[1.4] text-graphite">
                      <span className="font-medium text-ink-black">{a.variant_name}</span>
                      {a.primary_metric && a.value !== null ? ` · ${a.primary_metric}: ${a.value}` : ''}
                      {a.reason ? ` · "${a.reason}"` : ''}
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {history.audiences.length ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <Eyebrow>Audiences</Eyebrow>
          {history.audiences.map((a) => (
            <Badge key={a.id} variant="neutral">{a.label} · {a.size}</Badge>
          ))}
        </div>
      ) : null}
      <span className="text-[11px] leading-[1.4] text-smoke">{history.note}</span>
    </div>
  );
}

// The quick look: a right-hand drawer with the profile at a glance, what the
// person took part in, and the actions. Panel membership is the one switch
// here: a respondent joins the square, chats, calls and round tables, and
// a promoted respondent can step back out.
function PersonDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const navigate = useNavigate();
  const persona = usePersona(id);
  const history = usePersonaHistory(id);
  const audiences = useAudiences();
  const setPanel = useSetPanel();
  const update = useUpdateAudience();
  const [addTo, setAddTo] = useState('');
  const [note, setNote] = useState<string | null>(null);
  const p = persona.data;
  const profile = p?.profile ?? {};
  const saved = (audiences.data ?? []).filter((a) => a.kind === 'saved' && a.status !== 'building');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  function addToAudience() {
    const target = saved.find((a) => a.id === addTo);
    if (!target) return;
    if (target.persona_ids.includes(id)) {
      setNote(`Already in ${target.label}.`);
      return;
    }
    update.mutate(
      { id: target.id, body: { label: target.label, description: target.description ?? '', persona_ids: [...target.persona_ids, id] } },
      { onSuccess: () => setNote(`Added to ${target.label}.`), onError: (e) => setNote(e.message) },
    );
  }

  const text = (key: string): string | null => {
    const v = profile[key];
    return typeof v === 'string' && v.trim() ? v : null;
  };

  // Rendered at the body so no animated ancestor can pin the overlay.
  return createPortal(
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-label={p ? `About ${p.name}` : 'About this person'}>
      <button type="button" aria-label="Close" className="absolute inset-0 bg-ink-black/20" onClick={onClose} />
      <aside className="relative flex h-full w-full max-w-[520px] flex-col gap-5 overflow-y-auto bg-paper-white p-6 shadow-glow">
        <div className="flex items-start justify-between gap-3">
          {p ? (
            <div className="flex items-start gap-3">
              <PersonaPortrait persona={p} size={64} />
              <div className="flex min-w-0 flex-col gap-1">
                <span className="text-[18px] font-semibold leading-[1.2] tracking-[-0.36px] text-ink-black">{p.name}</span>
                <span className="text-[13px] leading-[1.3] text-smoke">{[p.occupation, p.age, p.segment_name].filter(Boolean).join(', ')}</span>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {roleBadge({ role: p.role ?? 'panel', status: p.status })}
                  <Badge variant="neutral">Synthetic</Badge>
                  <Badge variant="neutral">v{p.version}</Badge>
                </div>
              </div>
            </div>
          ) : (
            <Skeleton className="h-16 w-64" radius={22} />
          )}
          <button type="button" aria-label="Close" onClick={onClose} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ash-mist text-ink-black hover:bg-signal-blue hover:text-paper-white">
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        {p ? (
          <div className="flex flex-wrap gap-2">
            {p.status === 'active' || p.status === 'draft' ? (
              <PillButton variant="primary" onClick={() => navigate(`/personas/${p.id}`)}>Interview</PillButton>
            ) : null}
            {p.in_panel ? (
              <PillButton variant="ghost" onClick={() => navigate(`/personas/${p.id}?call=1`)}>
                <Phone size={14} aria-hidden="true" /> Call
              </PillButton>
            ) : null}
            {p.status !== 'rejected' && p.status !== 'retired' ? (
              p.in_panel ? (
                p.role === 'respondent' ? (
                  <PillButton variant="ghost" disabled={setPanel.isPending} onClick={() => setPanel.mutate({ id: p.id, panel: false })}>
                    Remove from panel
                  </PillButton>
                ) : null
              ) : (
                <PillButton variant="ghost" disabled={setPanel.isPending} onClick={() => setPanel.mutate({ id: p.id, panel: true })}>
                  Add to interactive panel
                </PillButton>
              )
            ) : null}
          </div>
        ) : null}
        {setPanel.isError ? <ErrorState className="py-0" message={setPanel.error.message} /> : null}
        {p && p.status === 'sample' ? (
          <span className="text-[12px] leading-[1.4] text-smoke">
            Built for experiments, so not in the square and not open to interviews or calls yet. Adding them to the panel makes them available for chats, calls and round tables; finished experiments keep their frozen copy either way.
          </span>
        ) : null}

        {p ? (
          <>
            {text('quote') ? <p className="font-display text-[22px] leading-[1.25] text-ink-black">"{text('quote')}"</p> : null}
            <PersonaFacts profile={profile} />
            <div className="grid grid-cols-1 gap-3">
              {(['context', 'motivation', 'barrier', 'buying_behavior', 'decision_style', 'media_diet'] as const).map((key) => {
                const value = profile[key];
                const shown = Array.isArray(value) ? value.map(String).join(', ') : typeof value === 'string' ? value : null;
                if (!shown) return null;
                return (
                  <div key={key} className="flex flex-col gap-0.5">
                    <Eyebrow>{key === 'buying_behavior' ? 'Buying behaviour' : key === 'decision_style' ? 'How they decide' : key === 'media_diet' ? 'Media diet' : key.charAt(0).toUpperCase() + key.slice(1)}</Eyebrow>
                    <span className="text-[13px] leading-[1.45] text-graphite">{shown}</span>
                  </div>
                );
              })}
            </div>
            <div className="flex flex-col gap-1 text-[12px] text-smoke">
              <span>Origin: {p.origin ? (p.origin.startsWith('sample:') ? 'built for an audience sample' : p.origin) : 'built from the research'}</span>
              {p.calibration && 'passed' in p.calibration ? <span>Calibration: {p.calibration.passed ? 'passed' : 'did not pass'}</span> : null}
            </div>
          </>
        ) : null}

        <div className="flex flex-col gap-2 border-t border-ash-mist pt-4">
          <Eyebrow>Took part in</Eyebrow>
          <HistoryList history={history.data} />
        </div>

        {saved.length ? (
          <div className="flex flex-col gap-2 border-t border-ash-mist pt-4">
            <Eyebrow>Add to a saved audience</Eyebrow>
            <div className="flex items-center gap-2">
              <SelectInput value={addTo} onChange={(e) => setAddTo(e.target.value)} className="min-w-0 flex-1">
                <option value="">Choose an audience</option>
                {saved.map((a) => (
                  <option key={a.id} value={a.id}>{a.label} ({a.count})</option>
                ))}
              </SelectInput>
              <PillButton variant="ghost" disabled={!addTo || update.isPending} onClick={addToAudience}>Add</PillButton>
            </div>
            {note ? <span className="text-[12px] text-graphite">{note}</span> : null}
          </div>
        ) : null}
      </aside>
    </div>,
    document.body,
  );
}

function PeopleView() {
  const [params, setParams] = useSearchParams();
  const who = (WHO.find((w) => w.key === params.get('who'))?.key ?? 'all') as Who;
  const q = params.get('q') ?? '';
  const segments = params.getAll('segment');
  const ageBands = params.getAll('age');
  const prices = params.getAll('price');
  const tookPart = params.get('took') === 'any' || params.get('took') === 'none' ? (params.get('took') as 'any' | 'none') : null;
  const sort = (SORTS.find((s) => s.key === params.get('sort'))?.key ?? 'name') as CustomerSort;
  const page = Math.max(0, Number(params.get('page') ?? 0) || 0);
  const person = params.get('person');
  const [search, setSearch] = useState(q);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      if (search.trim() !== q) update({ q: search.trim() || null, page: null });
    }, 250);
    return () => window.clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const query: CustomerQuery = useMemo(
    () => ({
      q,
      ...whoToQuery(who),
      segment_id: segments,
      age_band: ageBands,
      price: prices,
      took_part: tookPart,
      sort,
      limit: PAGE,
      offset: page * PAGE,
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [q, who, segments.join('|'), ageBands.join('|'), prices.join('|'), tookPart, sort, page],
  );
  const customers = useCustomers(query);
  const data = customers.data;

  function update(changes: Record<string, string | string[] | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
      else if (value !== null && value !== '') next.set(key, value);
    }
    setParams(next, { replace: true });
  }
  const toggle = (key: string, list: string[], value: string) => update({ [key]: list.includes(value) ? list.filter((v) => v !== value) : [...list, value], page: null });
  const filtered = Boolean(q || who !== 'all' || segments.length || ageBands.length || prices.length || tookPart);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE)) : 1;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-3">
        <TextInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by name, job, place, brand or pastime" className="min-w-[240px] flex-1" aria-label="Search people" />
        <SelectInput value={sort} onChange={(e) => update({ sort: e.target.value, page: null })} className="w-[180px]" aria-label="Sort people">
          {SORTS.map((s) => (
            <option key={s.key} value={s.key}>{s.label}</option>
          ))}
        </SelectInput>
      </div>
      <div className="flex flex-col gap-2.5">
        <div className="flex flex-wrap gap-2">
          {WHO.map((w) => (
            <FilterPill key={w.key} selected={who === w.key} onClick={() => update({ who: w.key === 'all' ? null : w.key, page: null })}>
              {w.label}
            </FilterPill>
          ))}
        </div>
        <Chips label="Segment" options={data?.facets.segments ?? []} picked={segments} onToggle={(k) => toggle('segment', segments, k)} />
        <Chips label="Age" options={data?.facets.age_bands ?? []} picked={ageBands} onToggle={(k) => toggle('age', ageBands, k)} />
        <Chips
          label="Price sensitivity"
          options={(data?.facets.price_sensitivity ?? []).map((f) => ({ ...f, label: f.key === 'high' ? 'High' : f.key === 'low' ? 'Low' : 'Medium' }))}
          picked={prices}
          onToggle={(k) => toggle('price', prices, k)}
        />
        <Chips
          label="Took part"
          options={[
            { key: 'any', label: 'In something', count: data?.facets.took_part },
            { key: 'none', label: 'Nothing yet', count: data ? data.total - data.facets.took_part : undefined },
          ]}
          picked={tookPart ? [tookPart] : []}
          onToggle={(k) => update({ took: tookPart === k ? null : k, page: null })}
        />
      </div>
      {data ? (
        <span className="text-[13px] text-smoke">
          {data.total} {data.total === 1 ? 'person' : 'people'}
          {filtered ? ' match' : ''} · {data.facets.in_panel} in the panel · {data.facets.took_part} took part in something
        </span>
      ) : null}

      {customers.isLoading ? (
        <CardGridSkeleton />
      ) : customers.isError ? (
        <ErrorState message="People could not be loaded. Check that the Agora backend is running, then try again." onRetry={() => void customers.refetch()} />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title={filtered ? 'Nobody matches' : 'No people yet'}
          body={filtered ? 'Loosen a filter or clear the search.' : 'Synthesize a persona pool from the brief, or build an audience sample for an experiment.'}
          cta={filtered ? { label: 'Clear filters', onClick: () => update({ q: null, who: null, segment: null, age: null, price: null, took: null, page: null }) } : undefined}
        />
      ) : (
        <>
          <div className={cn('grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3', customers.isFetching && 'opacity-70')}>
            {data.items.map((row) => (
              <PersonaCard key={row.id} row={row} onOpen={() => update({ person: row.id })} />
            ))}
          </div>
          {pages > 1 ? (
            <div className="flex items-center justify-between gap-3">
              <PillButton variant="ghost" disabled={page === 0} onClick={() => update({ page: page === 1 ? null : String(page - 1) })}>Previous</PillButton>
              <span className="text-[13px] tabular-nums text-smoke">
                {page * PAGE + 1} to {Math.min((page + 1) * PAGE, data.total)} of {data.total}
              </span>
              <PillButton variant="ghost" disabled={page + 1 >= pages} onClick={() => update({ page: String(page + 1) })}>Next</PillButton>
            </div>
          ) : null}
        </>
      )}
      {person ? <PersonDrawer id={person} onClose={() => update({ person: null })} /> : null}
    </div>
  );
}

// ----------------------------------------------------------------- audiences

function AudienceEditor({ audience, onDone }: { audience: Audience | null; onDone: () => void }) {
  const create = useCreateAudience();
  const update = useUpdateAudience();
  const [label, setLabel] = useState(audience?.label ?? '');
  const [description, setDescription] = useState(audience?.description ?? '');
  const [ids, setIds] = useState<string[]>(audience?.persona_ids ?? []);
  const [search, setSearch] = useState('');
  const results = useCustomers({ q: search, status: ['active', 'draft', 'sample'], limit: 12, sort: 'name' });
  const members = useCustomers({ status: ['active', 'draft', 'sample', 'rejected', 'retired'], limit: 200, sort: 'name' });
  const names = useMemo(() => Object.fromEntries((members.data?.items ?? []).map((r) => [r.id, r])), [members.data]);
  const pending = create.isPending || update.isPending;
  const error = create.error ?? update.error;

  function save() {
    const body = { label: label.trim(), description: description.trim(), persona_ids: ids };
    if (audience) update.mutate({ id: audience.id, body }, { onSuccess: onDone });
    else create.mutate(body, { onSuccess: onDone });
  }

  return (
    <Card radius={26} className="flex flex-col gap-4">
      <PageTitle as="h2" className="text-[22px]">{audience ? `Edit ${audience.label}` : 'New saved audience'}</PageTitle>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <label className="flex flex-col gap-1.5">
          <Eyebrow>Name</Eyebrow>
          <TextInput value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Deal hunters under 30" />
        </label>
        <label className="flex flex-col gap-1.5">
          <Eyebrow>Description (optional)</Eyebrow>
          <TextArea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="What this set is for" />
        </label>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-2">
          <Eyebrow>Members · {ids.length}</Eyebrow>
          {ids.length === 0 ? (
            <span className="text-[13px] text-smoke">Nobody yet. Search on the right, or add people from the People tab.</span>
          ) : (
            <ul className="flex max-h-[320px] flex-col gap-1 overflow-y-auto">
              {ids.map((id) => {
                const row = names[id];
                return (
                  <li key={id} className="flex items-center justify-between gap-2 rounded-[10px] bg-ash-mist px-3 py-1.5 text-[13px]">
                    <span className="truncate text-ink-black">{row ? `${row.name}${row.segment_name ? ` · ${row.segment_name}` : ''}` : id}</span>
                    <button type="button" className="text-[12px] text-smoke hover:text-ink-black" onClick={() => setIds(ids.filter((x) => x !== id))}>Remove</button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <Eyebrow>Add people</Eyebrow>
          <TextInput value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search people to add" aria-label="Search people to add" />
          <ul className="flex max-h-[280px] flex-col gap-1 overflow-y-auto">
            {(results.data?.items ?? []).filter((r) => !ids.includes(r.id)).map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-2 rounded-[10px] px-3 py-1.5 text-[13px] shadow-hairline">
                <span className="truncate text-ink-black">{r.name}{r.segment_name ? ` · ${r.segment_name}` : ''}{r.occupation ? ` · ${r.occupation}` : ''}</span>
                <button type="button" className="text-[12px] font-medium text-signal-blue" onClick={() => setIds([...ids, r.id])}>Add</button>
              </li>
            ))}
          </ul>
          {results.data && results.data.total > 12 ? <span className="text-[12px] text-smoke">Showing 12 of {results.data.total}. Narrow the search to find others.</span> : null}
        </div>
      </div>
      {error ? <ErrorState className="py-0" message={error.message} /> : null}
      <div className="flex justify-end gap-2">
        <PillButton variant="ghost" onClick={onDone} disabled={pending}>Cancel</PillButton>
        <PillButton variant="primary" onClick={save} disabled={pending || !label.trim()}>{pending ? 'Saving...' : 'Save audience'}</PillButton>
      </div>
    </Card>
  );
}

function AudienceCard({ audience, onEdit }: { audience: Audience; onEdit: () => void }) {
  const navigate = useNavigate();
  const duplicate = useDuplicateAudience();
  const remove = useDeleteAudience();
  const [confirm, setConfirm] = useState(false);
  const saved = audience.kind === 'saved';
  const finished = audience.used_by.filter((e) => e.snapshot);
  return (
    <Card radius={22} className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-[16px] font-semibold leading-[1.2] tracking-[-0.32px] text-ink-black">{audience.label}</span>
          {audience.description ? <span className="text-[13px] leading-[1.4] text-smoke">{audience.description}</span> : null}
          <span className="text-[12px] text-smoke">
            {audience.count} people{audience.present < audience.count ? ` (${audience.present} still present)` : ''} · calibration {audience.calibration}
            {audience.updated_at ? ` · updated ${formatWhen(audience.updated_at)}` : ''}
          </span>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <Badge variant={saved ? 'blue-tint' : 'neutral'}>{saved ? 'Saved set' : 'Built sample'}</Badge>
          {audience.status !== 'ready' ? <Badge variant={audience.status === 'failed' ? 'outline' : 'neutral'}>{audience.status}</Badge> : null}
        </div>
      </div>
      {audience.used_by.length ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <Eyebrow>Used by</Eyebrow>
          {audience.used_by.map((e) => (
            <button key={e.id} type="button" className="rounded-[6px] bg-ash-mist px-2 py-0.5 text-[12px] font-medium text-graphite hover:text-signal-blue" onClick={() => navigate(`/vera/experiments/${e.id}`)}>
              {e.name} · {e.status}
            </button>
          ))}
        </div>
      ) : null}
      {finished.length ? (
        <span className="text-[12px] leading-[1.4] text-smoke">
          Editing this set changes nothing for the {finished.length} finished run{finished.length === 1 ? '' : 's'}: each kept its own frozen copy of who took part.
        </span>
      ) : null}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
        <PillButton variant="ghost" onClick={onEdit} disabled={audience.status === 'building'}>Edit</PillButton>
        <PillButton variant="ghost" onClick={() => duplicate.mutate(audience.id)} disabled={duplicate.isPending}>Duplicate</PillButton>
        {confirm ? (
          <>
            <span className="text-[12px] text-graphite">Delete this audience? The people stay.</span>
            <PillButton variant="primary" onClick={() => remove.mutate(audience.id, { onSettled: () => setConfirm(false) })} disabled={remove.isPending}>Yes, delete</PillButton>
            <PillButton variant="ghost" onClick={() => setConfirm(false)}>Keep</PillButton>
          </>
        ) : (
          <PillButton variant="ghost" onClick={() => setConfirm(true)}>Delete</PillButton>
        )}
      </div>
      {remove.isError ? <ErrorState className="py-0" message={remove.error.message} /> : null}
      {duplicate.isError ? <ErrorState className="py-0" message={duplicate.error.message} /> : null}
    </Card>
  );
}

function AudiencesView() {
  const audiences = useAudiences();
  const experiments = useExperiments();
  const navigate = useNavigate();
  const [editing, setEditing] = useState<Audience | null | 'new'>(null);
  const [showFrozen, setShowFrozen] = useState(false);
  const frozen = (experiments.data ?? []).filter((e) => e.execution?.audience);

  if (audiences.isLoading) return <Skeleton className="h-48 w-full" radius={22} />;
  if (audiences.isError) return <ErrorState message="Audiences could not be loaded." onRetry={() => void audiences.refetch()} />;
  const rows = audiences.data ?? [];
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[640px] text-[13px] leading-[1.45] text-graphite">
          Built samples come from the generator; saved sets are picked by hand. Both can be reused across experiments and stay editable, because every run keeps its own frozen copy of who took part.
        </p>
        <PillButton variant="primary" onClick={() => setEditing('new')}>New saved audience</PillButton>
      </div>
      {editing ? <AudienceEditor audience={editing === 'new' ? null : editing} onDone={() => setEditing(null)} /> : null}
      {rows.length === 0 ? (
        <EmptyState title="No audiences yet" body="Save a set of people here, or build a sample from the experiment wizard." />
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {rows.map((a) => (
            <AudienceCard key={a.id} audience={a} onEdit={() => setEditing(a)} />
          ))}
        </div>
      )}
      {frozen.length ? (
        <Card radius={22} className="flex flex-col gap-3">
          <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setShowFrozen((o) => !o)} aria-expanded={showFrozen}>
            <span className="text-[16px] font-semibold tracking-[-0.32px] text-ink-black">Frozen at run · {frozen.length}</span>
            <ChevronDown size={18} className={cn('text-smoke transition-transform', showFrozen && 'rotate-180')} />
          </button>
          {showFrozen ? (
            <ul className="flex flex-col gap-2">
              {frozen.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-3 rounded-[14px] bg-ash-mist p-3">
                  <div className="flex min-w-0 flex-col">
                    <span className="truncate text-[14px] font-medium text-ink-black">{e.name}</span>
                    <span className="text-[12px] text-smoke">
                      {e.execution?.audience?.persona_ids.length ?? e.execution?.respondents ?? 0} people{e.execution?.audience?.label ? ` from ${e.execution.audience.label}` : ''} · read-only copy of who took part
                    </span>
                  </div>
                  <PillButton variant="ghost" onClick={() => navigate(`/vera/experiments/${e.id}`)}>Open</PillButton>
                </li>
              ))}
            </ul>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------- page

export default function Personas() {
  const [searchParams, setSearchParams] = useSearchParams();
  // Old deep links used ?status=; they land on the People tab with the
  // matching "who" chip so nothing that was bookmarked breaks.
  const legacy = searchParams.get('status');
  const view: View = (VIEWS.find((v) => v.key === searchParams.get('view'))?.key ?? (legacy ? 'people' : 'people')) as View;
  const { data: allPersonas } = usePersonas();
  const statusQ = useStatus();
  const counts = statusQ.data?.personas;
  const { data: prime } = usePrimeStatus();
  const priming = prime?.state === 'priming' || (prime?.state === 'needed' && Boolean(prime.auto_prime));
  const archetypes = useArchetypes();
  const audiences = useAudiences();

  useEffect(() => {
    if (!legacy) return;
    const next = new URLSearchParams(searchParams);
    next.delete('status');
    next.set('view', 'people');
    if (legacy === 'active') next.set('who', 'panel');
    else if (legacy === 'draft' || legacy === 'rejected') next.set('who', legacy);
    setSearchParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [legacy]);

  const calibrationStatus = counts ? (counts.rejected > 0 ? `${counts.rejected} rejected` : counts.active > 0 ? 'passed' : undefined) : undefined;
  const people = counts ? counts.active + counts.draft + (counts.sample ?? 0) : undefined;

  function setView(next: View, extra: Record<string, string> = {}) {
    const params = new URLSearchParams();
    params.set('view', next);
    for (const [k, v] of Object.entries(extra)) params.set(k, v);
    setSearchParams(params);
  }

  return (
    <PageShell>
      {allPersonas && allPersonas.length > 0 ? <AgoraSquare personas={allPersonas} /> : null}
      <AgoraDesk />

      <PageTitle>Customers</PageTitle>

      <ValidityFrame
        variant="banner"
        headline="Synthetic customers simulated from the brief"
        body="Profiles, backstories and answers are simulations built from the research. No real people are represented, and nothing here is a customer record."
        personaCount={counts?.active}
        calibrationStatus={calibrationStatus}
      />

      <div className="flex flex-wrap items-center gap-3">
        {VIEWS.map((v) => {
          const count = v.key === 'archetypes' ? archetypes.data?.length : v.key === 'people' ? people : audiences.data?.length;
          return (
            <FilterPill key={v.key} selected={view === v.key} onClick={() => setView(v.key)}>
              {v.label}
              {typeof count === 'number' ? <span className="ml-1.5 tabular-nums opacity-60">{count}</span> : null}
            </FilterPill>
          );
        })}
      </div>

      {priming ? (
        <Card radius={22}>
          <PrimingPill active={prime?.active ?? 0} target={prime?.target ?? 0} note="New personas appear here automatically." />
        </Card>
      ) : null}

      {view === 'archetypes' ? <ArchetypesView onSeePeople={(segmentId) => setView('people', { segment: segmentId })} /> : null}
      {view === 'people' ? <PeopleView /> : null}
      {view === 'audiences' ? <AudiencesView /> : null}
    </PageShell>
  );
}
