import { useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  BarChart3,
  Bookmark,
  ChevronDown,
  FlaskConical,
  Heart,
  Hourglass,
  MessageCircle,
  MousePointerClick,
  Play,
  Share2,
  ShoppingBag,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import {
  Badge,
  Card,
  ErrorState,
  Explain,
  Eyebrow,
  FilterPill,
  Markdown,
  PageShell,
  PageTitle,
  PillButton,
  SelectInput,
  Skeleton,
  StatusBadge,
  TextInput,
  ValidityFrame,
  type BadgeVariant,
} from '../components/ui';
import { cn } from '../lib/cn';
import {
  chartsFor,
  decisionSummary,
  effectMagnitude,
  effectName,
  formatDifference,
  formatEstimate,
  formatMoney,
  formatP,
  readings,
  testName,
  whyThisTest,
  type ChartKind,
} from '../lib/explain';
import { useAnalysis, useExperiment, useExperimentCatalogue } from '../lib/queries';
import { exportUrls, type Analysis, type AnalyseBody, type Classification, type MetricAnalysis, type RespondentRow } from '../lib/api';
import { BarsWithCi, DistributionBars, PairedSlope, ProfitBars, SegmentHeatmap, variantLabel } from '../world/experiment/charts';

const ALPHAS = [0.01, 0.05, 0.1];

// One icon per question the respondents answer, so a tile reads at a glance.
const METRIC_ICONS: Record<string, LucideIcon> = {
  click: MousePointerClick,
  rating: Sparkles,
  attention: Hourglass,
  recall: Bookmark,
  would_view: Play,
  view_seconds: Hourglass,
  like: Heart,
  comment: MessageCircle,
  save: Bookmark,
  share: Share2,
  interaction: Heart,
  purchase_intent: ShoppingBag,
  would_buy: ShoppingBag,
};

function verdictVariantFor(classification: Classification | null | undefined): BadgeVariant {
  if (!classification) return 'neutral';
  if (classification.statistical && classification.practical !== 'not_meaningful') return 'blue-tint';
  if (classification.inconclusive || classification.statistical === null) return 'outline';
  return 'neutral';
}

function decisionVariant(status: Analysis['decision']['status']): BadgeVariant {
  if (status === 'supported') return 'blue-tint';
  if (status === 'inconclusive') return 'outline';
  return 'neutral';
}

function Disclosure({ title, children, defaultOpen = false, aside }: { title: string; children: ReactNode; defaultOpen?: boolean; aside?: ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="flex flex-col gap-3 border-t border-ash-mist pt-3">
      <div className="flex items-center justify-between gap-2">
        <button type="button" className="flex items-center gap-2 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <ChevronDown size={16} className={cn('text-smoke transition-transform', open && 'rotate-180')} aria-hidden />
          <span className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">{title}</span>
        </button>
        {aside}
      </div>
      {open ? children : null}
    </div>
  );
}

function SectionTitle({ children, topic, extra, aside }: { children: ReactNode; topic?: Parameters<typeof Explain>[0]['topic']; extra?: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-1.5">
        <PageTitle as="h2" className="text-[22px]">{children}</PageTitle>
        {topic ? <Explain topic={topic} extra={extra} /> : null}
      </div>
      {aside}
    </div>
  );
}

// ------------------------------------------------------------------ tiles

function KpiTile({ metric, control, names, selected, onSelect }: { metric: MetricAnalysis; control: string; names: Record<string, string>; selected: boolean; onSelect: () => void }) {
  const binary = metric.type === 'binary';
  const comparison = metric.comparison;
  const top = comparison?.variants.find((v) => v.rank === 1) ?? null;
  const best = comparison?.vs_control.find((p) => p.variant === top?.letter) ?? null;
  const controlRow = comparison?.variants.find((v) => v.letter === control) ?? null;
  const Icon = METRIC_ICONS[metric.key] ?? BarChart3;
  const delta = best && best.estimate !== null && best.estimate !== undefined ? best.estimate : null;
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
      className={cn('flex flex-col gap-2 p-4', selected && 'ring-2 ring-signal-blue shadow-none')}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <Eyebrow className="truncate">{metric.label}</Eyebrow>
          {metric.primary ? <Badge variant="blue-tint" className="self-start">Primary</Badge> : metric.custom ? <Badge variant="neutral" className="self-start">Your KPI</Badge> : null}
        </div>
        <span className={cn('inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full', selected ? 'bg-signal-blue text-paper-white' : 'bg-ash-mist text-ink-black')}>
          <Icon size={17} aria-hidden />
        </span>
      </div>
      <span className="text-[32px] leading-[1.05] font-semibold tabular-nums tracking-[-0.02em] text-ink-black">
        {top ? formatEstimate(top.estimate, binary) : 'n/a'}
      </span>
      <div className="flex flex-wrap items-center gap-1.5">
        {delta !== null && top && top.letter !== control ? (
          <Badge variant={verdictVariantFor(best?.classification)} className="tabular-nums">
            {formatDifference(delta, binary)} vs {variantLabel(control, names)}
          </Badge>
        ) : top && top.letter === control && comparison ? (
          <Badge variant="neutral">Control leads</Badge>
        ) : null}
        <span className="text-[12px] leading-[1.4] text-smoke">
          {top ? `${variantLabel(top.letter, names)} highest` : 'No usable answers'}
          {top && controlRow && top.letter !== control ? ` · ${variantLabel(control, names)} ${formatEstimate(controlRow.estimate, binary)}` : ''}
        </span>
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ table

function PairwiseTable({ metric, names }: { metric: MetricAnalysis; names: Record<string, string> }) {
  const binary = metric.type === 'binary';
  const comparison = metric.comparison;
  if (!comparison) return null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-[13px] tracking-[-0.26px]">
        <thead>
          <tr className="text-smoke">
            <th className="py-2 pr-3 font-medium">Comparison</th>
            <th className="py-2 pr-3 font-medium"><span className="inline-flex items-center gap-1">Difference <Explain topic="delta" /></span></th>
            <th className="py-2 pr-3 font-medium"><span className="inline-flex items-center gap-1">95% CI <Explain topic="ci" /></span></th>
            <th className="py-2 pr-3 font-medium"><span className="inline-flex items-center gap-1">p (adjusted) <Explain topic="holm" /></span></th>
            <th className="py-2 pr-3 font-medium"><span className="inline-flex items-center gap-1">Effect size <Explain topic="effect" /></span></th>
            <th className="py-2 font-medium">Reading</th>
          </tr>
        </thead>
        <tbody>
          {comparison.pairwise.map((pair) => (
            <tr key={`${pair.a}${pair.b}`} className="border-t border-ash-mist align-top text-ink-black">
              <td className="py-2 pr-3 font-medium">
                {variantLabel(pair.a, names)} vs {variantLabel(pair.b, names)}
              </td>
              <td className="py-2 pr-3 tabular-nums">{formatDifference(pair.estimate, binary)}</td>
              <td className="py-2 pr-3 tabular-nums">{pair.ci ? `${formatDifference(pair.ci[0], binary)} to ${formatDifference(pair.ci[1], binary)}` : 'n/a'}</td>
              <td className="py-2 pr-3 tabular-nums">{formatP(pair.adjusted_p)}</td>
              <td className="py-2 pr-3">
                {pair.effect_size?.value === null || pair.effect_size?.value === undefined
                  ? 'n/a'
                  : `${effectName(pair.effect_size.name)} ${pair.effect_size.value.toFixed(2)} (${effectMagnitude(pair.effect_size.name, pair.effect_size.value)})`}
              </td>
              <td className="py-2">
                <Badge variant={verdictVariantFor(pair.classification)}>{pair.classification.verdict}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Readings({ metric, names }: { metric: MetricAnalysis; names: Record<string, string> }) {
  const comparison = metric.comparison;
  const top = comparison?.variants.find((v) => v.rank === 1) ?? null;
  const pair = comparison?.vs_control.find((p) => p.variant === top?.letter) ?? comparison?.vs_control[0] ?? null;
  const words = readings(pair?.classification);
  const binary = metric.type === 'binary';
  const tile = (label: string, topic: 'simulated' | 'statistical' | 'practical', value: string, note: string) => (
    <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
      <span className="inline-flex items-center gap-1"><Eyebrow>{label}</Eyebrow><Explain topic={topic} /></span>
      <span className="text-[15px] font-semibold leading-[1.35] text-ink-black">{value}</span>
      <span className="text-[12px] leading-[1.4] text-smoke">{note}</span>
    </div>
  );
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
      {tile(
        'What they said',
        'simulated',
        top ? `${variantLabel(top.letter, names)} ${formatEstimate(top.estimate, binary)}${pair && pair.estimate !== null ? `, ${formatDifference(pair.estimate, binary)} against ${variantLabel(pair.control, names)}` : ''}` : 'No usable answers',
        words.simulated,
      )}
      {tile('Could it be chance?', 'statistical', pair ? formatP(pair.adjusted_p) : 'n/a', words.statistical)}
      {tile(
        'Does it matter?',
        'practical',
        comparison?.threshold === null || comparison?.threshold === undefined ? 'No threshold set' : `Threshold ${formatDifference(comparison.threshold, binary)}`,
        words.practical,
      )}
    </div>
  );
}

// ------------------------------------------------------------- respondents

function Respondents({ analysis, metric, names, picked, onPick, linkable }: { analysis: Analysis; metric: MetricAnalysis; names: Record<string, string>; picked: string[]; onPick: (ids: string[]) => void; linkable: boolean }) {
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const letters = analysis.view.variants;
  const rows = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return analysis.respondents.filter((r) => !needle || r.name.toLowerCase().includes(needle) || (r.segment ?? '').toLowerCase().includes(needle) || (r.occupation ?? '').toLowerCase().includes(needle));
  }, [analysis.respondents, search]);
  const binary = metric.type === 'binary';
  const value = (row: RespondentRow, letter: string) => {
    const values = row.variants[letter]?.measures[metric.key];
    if (!values?.length) return null;
    return values.reduce((s, v) => s + v, 0) / values.length;
  };
  function toggle(id: string) {
    onPick(picked.includes(id) ? picked.filter((p) => p !== id) : [...picked, id]);
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TextInput className="max-w-[280px]" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a respondent" />
        <span className="text-[12px] text-smoke">
          {picked.length ? `${picked.length} ticked: the dashboard is filtered to them.` : 'Tick people to filter the dashboard. Click a name for their reasons.'}
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-[13px] tracking-[-0.26px]">
          <thead>
            <tr className="text-smoke">
              <th className="py-2 pr-2 font-medium" />
              <th className="py-2 pr-3 font-medium">Respondent</th>
              <th className="py-2 pr-3 font-medium">Segment</th>
              <th className="py-2 pr-3 font-medium">Saw</th>
              {letters.map((l) => (
                <th key={l} className="py-2 pr-3 font-medium">
                  {variantLabel(l, names)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const expanded = open === row.persona_id;
              return [
                <tr key={row.persona_id} className="border-t border-ash-mist text-ink-black">
                  <td className="py-2 pr-2">
                    <input type="checkbox" checked={picked.includes(row.persona_id)} onChange={() => toggle(row.persona_id)} aria-label={`Filter to ${row.name}`} />
                  </td>
                  <td className="py-2 pr-3">
                    <button type="button" className="text-left font-medium hover:text-signal-blue" onClick={() => setOpen(expanded ? null : row.persona_id)} aria-expanded={expanded}>
                      {row.name}
                    </button>
                    <span className="block text-[12px] text-smoke">{[row.age ? `${row.age}` : null, row.occupation].filter(Boolean).join(', ')}</span>
                  </td>
                  <td className="py-2 pr-3 text-graphite">{row.segment ?? '-'}</td>
                  <td className="py-2 pr-3 text-graphite">{row.order.join(' then ')}</td>
                  {letters.map((l) => (
                    <td key={l} className="py-2 pr-3 tabular-nums">
                      {row.variants[l] ? formatEstimate(value(row, l), binary) : '-'}
                    </td>
                  ))}
                </tr>,
                expanded ? (
                  <tr key={`${row.persona_id}-detail`} className="bg-ash-mist/60 text-ink-black">
                    <td />
                    <td colSpan={3 + letters.length} className="px-3 py-3">
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                        {letters.map((l) => {
                          const slot = row.variants[l];
                          if (!slot) return null;
                          return (
                            <div key={l} className="flex flex-col gap-1 rounded-[12px] bg-paper-white p-3">
                              <span className="text-[13px] font-semibold">{variantLabel(l, names)}</span>
                              <span className="text-[12px] text-graphite">
                                {Object.entries(slot.measures)
                                  .map(([k, v]) => `${analysis.metrics[k]?.label ?? k}: ${formatEstimate(v.reduce((s, x) => s + x, 0) / v.length, analysis.metrics[k]?.type === 'binary')}`)
                                  .join(' · ')}
                                {slot.errors ? ` · ${slot.errors} failed session${slot.errors === 1 ? '' : 's'}` : ''}
                              </span>
                              {slot.reasons.map((reason, i) => (
                                <p key={i} className="text-[13px] leading-[1.45] text-ink-black">“{reason}”</p>
                              ))}
                            </div>
                          );
                        })}
                      </div>
                      {linkable ? (
                        <Link to={`/personas/${row.persona_id}`} className="mt-2 inline-block text-[12px] text-signal-blue">
                          Open {row.name}
                        </Link>
                      ) : null}
                    </td>
                  </tr>
                ) : null,
              ];
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// -------------------------------------------------------------- dashboard

function Dashboard({ experimentId, registered, sample }: { experimentId: string; registered: Analysis; sample: boolean }) {
  const catalogue = useExperimentCatalogue();
  const [variants, setVariants] = useState<string[]>(registered.plan.variants);
  const [segments, setSegments] = useState<string[]>([]);
  const [personas, setPersonas] = useState<string[]>([]);
  const [metric, setMetric] = useState(registered.plan.primary_metric);
  const [alpha, setAlpha] = useState(registered.plan.alpha);
  const [assumptions, setAssumptions] = useState<Record<string, number>>({});
  const [chart, setChart] = useState<ChartKind | null>(null);

  const body = useMemo<AnalyseBody>(() => {
    const out: AnalyseBody = {};
    if (variants.length !== registered.plan.variants.length) out.variants = variants;
    if (segments.length) out.segment_ids = segments;
    if (personas.length) out.persona_ids = personas;
    if (metric !== registered.plan.primary_metric) out.metric = metric;
    if (alpha !== registered.plan.alpha) out.alpha = alpha;
    if (Object.keys(assumptions).length) out.assumptions = assumptions;
    return out;
  }, [variants, segments, personas, metric, alpha, assumptions, registered.plan]);
  const isRegistered = Object.keys(body).length === 0;
  const query = useAnalysis(experimentId, body, !isRegistered);
  const analysis = isRegistered ? registered : query.data ?? registered;

  const names = useMemo(() => Object.fromEntries(Object.entries(analysis.variants).map(([l, v]) => [l, v.name || l])), [analysis.variants]);
  const current = analysis.metrics[metric] ?? analysis.metrics[analysis.primary];
  const control = current.comparison?.control ?? analysis.plan.variants[0];
  const highest = current.comparison?.decision.highest ?? null;
  const kinds = chartsFor(current, analysis.plan.design);
  const kind = chart && kinds.includes(chart) ? chart : kinds[0];
  const allSegments = registered.metrics[registered.primary].by_segment;
  const objectiveLabel = catalogue.data?.objectives.find((o) => o.key === analysis.objective)?.label ?? analysis.objective;
  const objectiveCaveat = catalogue.data?.objectives.find((o) => o.key === analysis.objective)?.caveat ?? analysis.objective_caveat ?? null;

  function reset() {
    setVariants(registered.plan.variants);
    setSegments([]);
    setPersonas([]);
    setMetric(registered.plan.primary_metric);
    setAlpha(registered.plan.alpha);
    setAssumptions({});
  }
  function toggleVariant(letter: string) {
    setVariants((now) => (now.includes(letter) ? (now.length > 2 ? now.filter((l) => l !== letter) : now) : [...now, letter].sort()));
  }
  function toggleSegment(id: string) {
    setSegments((now) => (now.includes(id) ? now.filter((s) => s !== id) : [...now, id]));
  }

  const cb = analysis.cost_benefit;
  const assume = cb.traditional.assumptions;
  const chartTopic: Record<ChartKind, 'chart_bars' | 'chart_paired' | 'chart_distribution' | 'chart_heatmap'> = {
    bars: 'chart_bars',
    paired: 'chart_paired',
    distribution: 'chart_distribution',
    heatmap: 'chart_heatmap',
  };
  const statements = analysis.plan.statements;

  return (
    <div className="flex flex-col gap-5">
      {sample ? (
        <ValidityFrame
          variant="banner"
          headline="Sample experiment: demonstration data"
          body="A finished run on Rhode, kept with Juno as a worked example. The thirty respondents and their answers come from a scripted stand-in model, not a live run; the statistics are computed from those stored answers exactly as for your own experiments. Nothing here is saved to your project."
          personaCount={analysis.respondents_total}
        />
      ) : (
        <ValidityFrame variant="banner" headline="Synthetic experiment, not market evidence" body={analysis.simulation_note} personaCount={analysis.respondents_total} validationCount={0} />
      )}

      <Card radius={26} className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={decisionVariant(analysis.decision.status)}>
            {analysis.decision.status === 'supported' ? 'Winner supported' : analysis.decision.status === 'partial' ? 'Partly supported' : analysis.decision.status === 'no_difference' ? 'No difference' : 'Inconclusive'}
          </Badge>
          <span className="inline-flex items-center gap-1">
            {analysis.exploratory ? <Badge variant="outline">Exploratory view</Badge> : <Badge variant="neutral">Registered view</Badge>}
            <Explain topic="exploratory" />
          </span>
          <span className="text-[12px] text-smoke">
            {objectiveLabel} · {analysis.respondents_in_view}{analysis.respondents_in_view !== analysis.respondents_total ? ` of ${analysis.respondents_total}` : ''} respondents · {analysis.plan.design === 'paired' ? 'everyone judged every variant' : 'one variant each'}
          </span>
          <Explain
            topic="verdict"
            className="ml-auto"
            align="right"
            extra={
              <>
                {statements ? (
                  <>
                    <p><span className="font-semibold text-ink-black">Null, as registered: </span>{statements.null}</p>
                    <p><span className="font-semibold text-ink-black">Alternative: </span>{statements.alternative}</p>
                  </>
                ) : null}
                <p><span className="font-semibold text-ink-black">Ranked by {analysis.ranking.label}: </span>{analysis.ranking.order.map((l) => variantLabel(l, names)).join(' > ') || 'n/a'}</p>
                {objectiveCaveat ? <p><span className="font-semibold text-ink-black">About this objective: </span>{objectiveCaveat}</p> : null}
              </>
            }
          />
        </div>
        <p className="text-[19px] font-semibold leading-[1.35] tracking-[-0.38px] text-ink-black">{decisionSummary(analysis.decision, names)}</p>
        <p className="text-[14px] leading-[1.5] text-graphite">{analysis.decision.reason}</p>
        {analysis.exploratory ? (
          <p className="text-[12px] leading-[1.45] text-smoke">
            Exploratory because {analysis.exploratory_reasons.join('; ')}. The registered plan was {analysis.metrics[analysis.plan.primary_metric]?.label ?? analysis.plan.primary_metric} at alpha {analysis.plan.alpha}.
          </p>
        ) : null}
      </Card>

      <div className="flex flex-col gap-2">
        <span className="inline-flex items-center gap-1 px-1"><Eyebrow>Key results</Eyebrow><Explain topic="kpi" /></span>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-4">
          {Object.values(analysis.metrics).map((m) => (
            <KpiTile key={m.key} metric={m} control={control} names={names} selected={m.key === current.key} onSelect={() => setMetric(m.key)} />
          ))}
        </div>
      </div>

      <Card radius={26} className="flex flex-col gap-4">
        <SectionTitle
          topic={chartTopic[kind]}
          extra={analysis.execution?.vision_note ? <p>{analysis.execution.vision_note}</p> : undefined}
          aside={
            <div className="flex flex-wrap gap-2">
              {kinds.map((k) => (
                <FilterPill key={k} selected={k === kind} onClick={() => setChart(k)}>
                  {k === 'bars' ? 'Averages' : k === 'paired' ? 'Per respondent' : k === 'distribution' ? 'Answers' : 'By segment'}
                </FilterPill>
              ))}
            </div>
          }
        >
          {current.label}
        </SectionTitle>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[14px] bg-ash-mist px-3 py-2">
          <span className="inline-flex items-center gap-1 text-[12px] text-smoke">Filters <Explain topic="filters" /></span>
          <div className="flex flex-wrap items-center gap-1.5">
            {registered.plan.variants.map((l) => (
              <FilterPill key={l} selected={variants.includes(l)} onClick={() => toggleVariant(l)} className="px-3 py-1 text-[12px]">
                {variantLabel(l, names)}
              </FilterPill>
            ))}
          </div>
          {allSegments.length > 1 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              {allSegments.map((s) => (
                <FilterPill key={s.segment_id} selected={segments.includes(s.segment_id)} onClick={() => toggleSegment(s.segment_id)} className="px-3 py-1 text-[12px]">
                  {s.segment}
                </FilterPill>
              ))}
            </div>
          ) : null}
          <label className="inline-flex items-center gap-1.5 text-[12px] text-smoke">
            Alpha
            <SelectInput className="w-[172px] py-1 text-[12px]" value={String(alpha)} onChange={(e) => setAlpha(Number(e.target.value))} aria-label="Alpha">
              {ALPHAS.map((a) => (
                <option key={a} value={String(a)}>
                  {a}{a === registered.plan.alpha ? ' (registered)' : ''}
                </option>
              ))}
            </SelectInput>
            <Explain topic="alpha" />
          </label>
          {personas.length ? (
            <FilterPill selected onClick={() => setPersonas([])} className="px-3 py-1 text-[12px]">
              {personas.length} respondent{personas.length === 1 ? '' : 's'} ticked · clear
            </FilterPill>
          ) : null}
          {query.isFetching ? <span className="text-[12px] text-smoke">Recomputing...</span> : null}
          {!isRegistered ? (
            <button type="button" onClick={reset} className="ml-auto text-[12px] font-medium text-signal-blue">
              Back to the registered view
            </button>
          ) : null}
        </div>
        {kind === 'bars' ? <BarsWithCi metric={current} names={names} highlight={highest} /> : null}
        {kind === 'paired' && variants.length >= 2 ? (
          <PairedSlope metric={current} respondents={analysis.respondents} letters={[variants[0], variants[1]]} names={names} onPick={(id) => setPersonas([id])} />
        ) : null}
        {kind === 'distribution' ? <DistributionBars metric={current} names={names} highlight={highest} /> : null}
        {kind === 'heatmap' ? <SegmentHeatmap metric={current} names={names} onPick={(id) => setSegments([id])} /> : null}
        <Readings metric={current} names={names} />
        <Disclosure
          title="Pairwise comparisons"
          aside={
            <Explain
              topic="pairwise"
              align="right"
              extra={
                <>
                  <p><span className="font-semibold text-ink-black">Test used: </span>{current.comparison ? `${testName(current.comparison.selection.pairwise)}${current.comparison.selection.correction ? `, ${testName(current.comparison.selection.correction)} across ${current.comparison.pairwise.length} comparisons` : ''}.` : 'none'}</p>
                  <p><span className="font-semibold text-ink-black">Why this test: </span>{whyThisTest(current.comparison)}</p>
                  <p>{analysis.hypothesis_result.statement}</p>
                </>
              }
            />
          }
        >
          <PairwiseTable metric={current} names={names} />
          <p className="text-[12px] leading-[1.5] text-smoke">
            {current.comparison ? `${testName(current.comparison.selection.pairwise)}${current.comparison.selection.correction ? `, ${testName(current.comparison.selection.correction)} across ${current.comparison.pairwise.length} comparisons` : ''}. ` : ''}
            {analysis.hypothesis_result.statement}
          </p>
        </Disclosure>
      </Card>

      {analysis.profitability ? (
        <Card radius={26} className="flex flex-col gap-4">
          <SectionTitle topic="profitability">Profitability</SectionTitle>
          <ProfitBars profitability={analysis.profitability} names={names} />
          <Disclosure title="Per-variant arithmetic">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-[13px] tracking-[-0.26px]">
                <thead>
                  <tr className="text-smoke">
                    <th className="py-2 pr-3 font-medium">Rank</th>
                    <th className="py-2 pr-3 font-medium">Variant</th>
                    <th className="py-2 pr-3 font-medium">Gross</th>
                    <th className="py-2 pr-3 font-medium">Cost</th>
                    <th className="py-2 pr-3 font-medium">Net per 1,000</th>
                    <th className="py-2 font-medium">95% CI</th>
                  </tr>
                </thead>
                <tbody>
                  {analysis.profitability.variants.map((row) => (
                    <tr key={row.letter} className="border-t border-ash-mist text-ink-black">
                      <td className="py-2 pr-3 font-semibold">{row.rank ?? '-'}</td>
                      <td className="py-2 pr-3">{variantLabel(row.letter, names)}</td>
                      <td className="py-2 pr-3 tabular-nums">{formatMoney(row.gross_per_mille)}</td>
                      <td className="py-2 pr-3 tabular-nums">{formatMoney(row.cost_per_mille)}</td>
                      <td className="py-2 pr-3 tabular-nums font-medium">{formatMoney(row.net_per_mille)}</td>
                      <td className="py-2 tabular-nums">{row.ci ? `${formatMoney(row.ci[0])} to ${formatMoney(row.ci[1])}` : 'n/a'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[12px] leading-[1.5] text-smoke">{analysis.profitability.note}</p>
          </Disclosure>
        </Card>
      ) : null}

      <Card radius={26} className="flex flex-col gap-4">
        <SectionTitle topic="cost">Cost and time against traditional research</SectionTitle>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
            <Eyebrow>Juno</Eyebrow>
            <span className="text-[26px] font-semibold tabular-nums text-ink-black">{cb.juno.usd === null ? 'n/a' : formatMoney(cb.juno.usd, 2)}</span>
            <span className="text-[12px] text-graphite">{cb.juno.respondents} synthetic respondents · {cb.juno.time}</span>
            <span className="text-[11px] text-smoke">List prices as of {cb.juno.prices_as_of}</span>
          </div>
          <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
            <Eyebrow>Online panel, do it yourself</Eyebrow>
            <span className="text-[26px] font-semibold tabular-nums text-ink-black">{formatMoney(cb.traditional.panel_only_usd)}</span>
            <span className="text-[12px] text-graphite">{cb.traditional.respondents} real respondents at {formatMoney(assume.cost_per_complete_usd, 2)} each · about {cb.traditional.fielding_days} fielding days</span>
          </div>
          <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
            <Eyebrow>Full-service concept test</Eyebrow>
            <span className="text-[26px] font-semibold tabular-nums text-ink-black">{formatMoney(cb.traditional.full_service_low_usd)} to {formatMoney(cb.traditional.full_service_high_usd)}</span>
            <span className="text-[12px] text-graphite">Agency-run, real respondents, weeks of fieldwork</span>
          </div>
        </div>
        <Disclosure title="Assumptions and sources">
          <p className="text-[13px] leading-[1.5] text-graphite">{cb.note}</p>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {(
              [
                ['cost_per_complete_usd', 'Cost per real complete ($)'],
                ['respondents_per_variant', 'Real respondents per variant'],
                ['fielding_days', 'Fielding days'],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex flex-col gap-1.5">
                <Eyebrow>{label}</Eyebrow>
                <TextInput
                  inputMode="decimal"
                  value={String(assumptions[key] ?? assume[key] ?? '')}
                  onChange={(e) => {
                    const value = Number(e.target.value);
                    setAssumptions((now) => ({ ...now, [key]: Number.isNaN(value) ? now[key] ?? assume[key] : value }));
                  }}
                />
              </label>
            ))}
          </div>
          <ul className="flex flex-col gap-1 text-[12px] text-smoke">
            {cb.traditional.sources.map((s) => (
              <li key={`${s.figure}-${s.note}`}>
                {s.note}{' '}
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noreferrer" className="text-signal-blue">
                    source
                  </a>
                ) : null}{' '}
                ({s.as_of})
              </li>
            ))}
          </ul>
        </Disclosure>
      </Card>

      <Card radius={26} className="flex flex-col gap-3">
        <SectionTitle
          topic="respondents"
          extra={
            analysis.execution?.audience ? (
              <p>
                {analysis.execution.audience.persona_ids.length} people were frozen when this ran{analysis.execution.audience.label ? `, from the audience "${analysis.execution.audience.label}"` : ''}. Later edits to that audience or to their profiles do not change this page.
              </p>
            ) : undefined
          }
          aside={
            !sample && analysis.execution?.audience ? (
              <Link to="/personas?view=people&took=any" className="text-[13px] font-medium text-signal-blue">
                Open them in Customers
              </Link>
            ) : null
          }
        >
          Respondents
        </SectionTitle>
        <Respondents analysis={analysis} metric={current} names={names} picked={personas} onPick={setPersonas} linkable={!sample} />
      </Card>

      <p className="px-1 text-[12px] leading-[1.5] text-smoke">{analysis.validation.note}</p>
    </div>
  );
}

// ------------------------------------------------------------------- page

export default function ExperimentDetail() {
  const { id } = useParams<{ id: string }>();
  const experiment = useExperiment(id ?? null);
  const [reportOpen, setReportOpen] = useState(false);

  if (experiment.isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-64 w-full" radius={26} />
      </PageShell>
    );
  }
  if (experiment.isError || !experiment.data) {
    return (
      <PageShell>
        <ErrorState message="The experiment could not be loaded. Check that the Agora backend is running, then try again." onRetry={() => void experiment.refetch()} />
      </PageShell>
    );
  }
  const data = experiment.data;
  const sample = Boolean(data.meta?.sample);
  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <PageTitle>{data.name || 'Experiment'}</PageTitle>
              {sample ? (
                <span className="inline-flex items-center gap-1">
                  <Badge variant="outline" className="gap-1"><FlaskConical size={12} aria-hidden /> Sample · demonstration data</Badge>
                  <Explain topic="sample_experiment" />
                </span>
              ) : (
                <StatusBadge status={data.status} />
              )}
            </div>
            <Link to="/vera/experiments" className="text-[13px] text-signal-blue">
              All experiments
            </Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {data.status === 'draft' ? (
              <Link to={`/vera/experiments/${data.id}/edit`}>
                <PillButton variant="primary">Continue setting up</PillButton>
              </Link>
            ) : null}
            {data.markdown && !sample ? (
              <a href={exportUrls.experiment(data.id)}>
                <PillButton variant="ghost">Download the report (Word)</PillButton>
              </a>
            ) : null}
            {data.markdown ? (
              <PillButton variant="ghost" onClick={() => setReportOpen((o) => !o)} aria-expanded={reportOpen}>
                {reportOpen ? 'Hide the written report' : 'Read the written report'}
              </PillButton>
            ) : null}
          </div>
        </div>
        {data.status === 'running' ? (
          <Card radius={26} className="flex flex-col gap-3">
            <p className="text-[16px] font-semibold text-ink-black">Your respondents are judging the variants...</p>
            <p className="text-[14px] text-graphite">
              {data.execution?.calls_planned ?? 0} isolated sessions across {data.execution?.respondents ?? 0} respondents. This page refreshes itself.
            </p>
            <Skeleton className="h-40 w-full" radius={22} />
          </Card>
        ) : null}
        {data.status === 'failed' ? (
          <ErrorState message={`The run did not finish: ${data.execution?.error ?? 'unknown error'}. The plan is kept; start a new experiment from it to try again.`} />
        ) : null}
        {reportOpen && data.markdown ? (
          <Card radius={26} className="flex flex-col gap-3">
            <SectionTitle topic="report">The written report</SectionTitle>
            <Markdown demoteHeadings>{data.markdown}</Markdown>
          </Card>
        ) : null}
        {data.status === 'complete' && data.result ? <Dashboard experimentId={data.id} registered={data.result} sample={sample} /> : null}
        {data.status === 'complete' && !data.result ? <ErrorState message="The run finished but no analysis was stored." /> : null}
      </div>
    </PageShell>
  );
}
