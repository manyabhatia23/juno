import { useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ChevronDown } from 'lucide-react';
import {
  Badge,
  Card,
  ErrorState,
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
  GLOSSARY,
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

function Disclosure({ title, children, defaultOpen = false }: { title: string; children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <Card radius={22} className="flex flex-col gap-3">
      <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="text-[16px] font-semibold tracking-[-0.32px] text-ink-black">{title}</span>
        <ChevronDown size={18} className={cn('text-smoke transition-transform', open && 'rotate-180')} />
      </button>
      {open ? children : null}
    </Card>
  );
}

// ------------------------------------------------------------------ cards

function KpiCard({ metric, control, names, selected, onSelect }: { metric: MetricAnalysis; control: string; names: Record<string, string>; selected: boolean; onSelect: () => void }) {
  const binary = metric.type === 'binary';
  const comparison = metric.comparison;
  const top = comparison?.variants.find((v) => v.rank === 1) ?? null;
  const best = comparison?.vs_control.find((p) => p.variant === top?.letter) ?? null;
  const controlRow = comparison?.variants.find((v) => v.letter === control) ?? null;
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
      className={cn('flex flex-col gap-2', selected && 'ring-2 ring-signal-blue shadow-none')}
    >
      <div className="flex items-start justify-between gap-2">
        <Eyebrow>{metric.label}</Eyebrow>
        {metric.primary ? <Badge variant="blue-tint">Primary</Badge> : metric.custom ? <Badge variant="neutral">Your KPI</Badge> : null}
      </div>
      <span className="text-[30px] leading-[1.1] font-semibold tabular-nums tracking-[-0.02em] text-ink-black">
        {top ? formatEstimate(top.estimate, binary) : 'n/a'}
      </span>
      <span className="text-[12px] leading-[1.4] text-graphite">
        {top ? `${variantLabel(top.letter, names)} highest` : 'No usable answers'}
        {top && controlRow && top.letter !== control ? ` · ${variantLabel(control, names)} ${formatEstimate(controlRow.estimate, binary)}` : ''}
      </span>
      {best ? (
        <Badge variant={verdictVariantFor(best.classification)} className="self-start">
          {best.classification.verdict}
        </Badge>
      ) : top && top.letter === control && comparison ? (
        <Badge variant="neutral" className="self-start">Control leads</Badge>
      ) : null}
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
            <th className="py-2 pr-3 font-medium">Difference</th>
            <th className="py-2 pr-3 font-medium">95% CI</th>
            <th className="py-2 pr-3 font-medium">p (adjusted)</th>
            <th className="py-2 pr-3 font-medium">Effect size</th>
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
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
      <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
        <Eyebrow>Simulated outcome</Eyebrow>
        <span className="text-[14px] leading-[1.4] text-ink-black">
          {top ? `${variantLabel(top.letter, names)} scored ${formatEstimate(top.estimate, binary)}` : 'No usable answers'}
          {pair && pair.estimate !== null ? `, ${formatDifference(pair.estimate, binary)} against ${variantLabel(pair.control, names)}.` : '.'}
        </span>
        <span className="text-[12px] text-smoke">{words.simulated}</span>
      </div>
      <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
        <Eyebrow>Statistical significance</Eyebrow>
        <span className="text-[14px] leading-[1.4] text-ink-black">{pair ? formatP(pair.adjusted_p) : 'n/a'}</span>
        <span className="text-[12px] text-smoke">{words.statistical}</span>
      </div>
      <div className="flex flex-col gap-1 rounded-[14px] bg-ash-mist px-4 py-3">
        <Eyebrow>Practical significance</Eyebrow>
        <span className="text-[14px] leading-[1.4] text-ink-black">
          {comparison?.threshold === null || comparison?.threshold === undefined ? 'No threshold set' : `Threshold ${formatDifference(comparison.threshold, binary)}`}
        </span>
        <span className="text-[12px] text-smoke">{words.practical}</span>
      </div>
    </div>
  );
}

// ------------------------------------------------------------- respondents

function Respondents({ analysis, metric, names, picked, onPick }: { analysis: Analysis; metric: MetricAnalysis; names: Record<string, string>; picked: string[]; onPick: (ids: string[]) => void }) {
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
          {picked.length ? `${picked.length} ticked: the view above is filtered to them.` : 'Tick respondents to filter the whole dashboard to them. Pairing is kept.'}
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
                    <button type="button" className="text-left font-medium hover:text-signal-blue" onClick={() => setOpen(expanded ? null : row.persona_id)}>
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
                      <Link to={`/personas/${row.persona_id}`} className="mt-2 inline-block text-[12px] text-signal-blue">
                        Open {row.name}
                      </Link>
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

function Dashboard({ experimentId, registered }: { experimentId: string; registered: Analysis }) {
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

  return (
    <div className="flex flex-col gap-6">
      <ValidityFrame
        variant="banner"
        headline="Synthetic experiment, not market evidence"
        body={analysis.simulation_note}
        personaCount={analysis.respondents_total}
        calibrationStatus={analysis.execution?.estimate ? undefined : undefined}
        validationCount={0}
      />

      <Card radius={26} className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={decisionVariant(analysis.decision.status)}>
            {analysis.decision.status === 'supported' ? 'Winner supported' : analysis.decision.status === 'partial' ? 'Partly supported' : analysis.decision.status === 'no_difference' ? 'No difference' : 'Inconclusive'}
          </Badge>
          {analysis.exploratory ? <Badge variant="outline">Exploratory view</Badge> : <Badge variant="neutral">Registered view</Badge>}
          <span className="text-[12px] text-smoke">
            {objectiveLabel} · {analysis.respondents_in_view}{analysis.respondents_in_view !== analysis.respondents_total ? ` of ${analysis.respondents_total}` : ''} respondents · {analysis.plan.design === 'paired' ? 'everyone judged every variant' : 'one variant each'}
          </span>
        </div>
        <p className="text-[18px] font-semibold leading-[1.35] tracking-[-0.36px] text-ink-black">{decisionSummary(analysis.decision, names)}</p>
        <p className="text-[14px] leading-[1.5] text-graphite">{analysis.decision.reason}</p>
        {analysis.exploratory ? (
          <p className="text-[13px] leading-[1.45] text-graphite">
            <span className="font-semibold text-ink-black">Why exploratory: </span>
            {analysis.exploratory_reasons.join('; ')}. The registered plan was {analysis.metrics[analysis.plan.primary_metric]?.label ?? analysis.plan.primary_metric} at alpha {analysis.plan.alpha}.
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[12px] text-smoke">Highest: {highest ? variantLabel(highest, names) : 'none'}</span>
          <span className="text-[12px] text-smoke">· Winner: {analysis.decision.winner ? variantLabel(analysis.decision.winner, names) : 'none'}</span>
          <span className="text-[12px] text-smoke">· Ranked by {analysis.ranking.label}: {analysis.ranking.order.map((l) => variantLabel(l, names)).join(' > ') || 'n/a'}</span>
        </div>
      </Card>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4">
        {Object.values(analysis.metrics).map((m) => (
          <KpiCard key={m.key} metric={m} control={control} names={names} selected={m.key === current.key} onSelect={() => setMetric(m.key)} />
        ))}
      </div>

      <Card radius={22} className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Eyebrow>Filters</Eyebrow>
          {!isRegistered ? (
            <PillButton variant="ghost" onClick={reset} className="px-4 py-1.5 text-[12px]">
              Back to the registered view
            </PillButton>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-20 text-[12px] text-smoke">Variants</span>
          {registered.plan.variants.map((l) => (
            <FilterPill key={l} selected={variants.includes(l)} onClick={() => toggleVariant(l)}>
              {variantLabel(l, names)}
            </FilterPill>
          ))}
        </div>
        {allSegments.length > 1 ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="w-20 text-[12px] text-smoke">Segments</span>
            {allSegments.map((s) => (
              <FilterPill key={s.segment_id} selected={segments.includes(s.segment_id)} onClick={() => toggleSegment(s.segment_id)}>
                {s.segment}
              </FilterPill>
            ))}
          </div>
        ) : null}
        <div className="flex flex-wrap items-center gap-3">
          <span className="w-20 text-[12px] text-smoke">Alpha</span>
          <SelectInput className="w-[200px]" value={String(alpha)} onChange={(e) => setAlpha(Number(e.target.value))}>
            {ALPHAS.map((a) => (
              <option key={a} value={String(a)}>
                {a}{a === registered.plan.alpha ? ' (registered)' : ''}
              </option>
            ))}
          </SelectInput>
          {personas.length ? (
            <FilterPill selected onClick={() => setPersonas([])}>
              {personas.length} respondent{personas.length === 1 ? '' : 's'} ticked · clear
            </FilterPill>
          ) : null}
          {query.isFetching ? <span className="text-[12px] text-smoke">Recomputing...</span> : null}
        </div>
      </Card>

      <Card radius={26} className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <PageTitle as="h2" className="text-[26px]">{current.label}</PageTitle>
            <span className="text-[13px] text-graphite">
              {current.type === 'binary' ? 'Share answering yes' : `Mean score${current.scale ? ` on a ${current.scale[0]} to ${current.scale[1]} scale` : ''}`}, with 95% confidence intervals. Blue marks the highest-performing variant.
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {kinds.map((k) => (
              <FilterPill key={k} selected={k === kind} onClick={() => setChart(k)}>
                {k === 'bars' ? 'Averages' : k === 'paired' ? 'Per respondent' : k === 'distribution' ? 'Answers' : 'By segment'}
              </FilterPill>
            ))}
          </div>
        </div>
        {kind === 'bars' ? <BarsWithCi metric={current} names={names} highlight={highest} /> : null}
        {kind === 'paired' && variants.length >= 2 ? (
          <PairedSlope metric={current} respondents={analysis.respondents} letters={[variants[0], variants[1]]} names={names} onPick={(id) => setPersonas([id])} />
        ) : null}
        {kind === 'distribution' ? <DistributionBars metric={current} names={names} highlight={highest} /> : null}
        {kind === 'heatmap' ? <SegmentHeatmap metric={current} names={names} onPick={(id) => setSegments([id])} /> : null}
        <Readings metric={current} names={names} />
        <PairwiseTable metric={current} names={names} />
        <p className="text-[12px] leading-[1.5] text-smoke">
          {current.comparison ? `${testName(current.comparison.selection.pairwise)}${current.comparison.selection.correction ? `, ${testName(current.comparison.selection.correction)} across ${current.comparison.pairwise.length} comparisons` : ''}. ` : ''}
          {analysis.hypothesis_result.statement}
        </p>
      </Card>

      {analysis.profitability ? (
        <Card radius={26} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <PageTitle as="h2" className="text-[26px]">Profitability</PageTitle>
            <span className="text-[13px] text-graphite">Expected net value per 1,000 exposures from the simulated outcome rates and the values you entered.</span>
          </div>
          <ProfitBars profitability={analysis.profitability} names={names} />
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
        </Card>
      ) : null}

      <Card radius={26} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <PageTitle as="h2" className="text-[26px]">Cost and time against traditional research</PageTitle>
          <span className="text-[13px] text-graphite">{cb.note}</span>
        </div>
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
        <details className="text-[12px] text-smoke">
          <summary className="cursor-pointer">Where the benchmarks come from</summary>
          <ul className="mt-2 flex flex-col gap-1">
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
        </details>
      </Card>

      <Card radius={26} className="flex flex-col gap-3">
        <PageTitle as="h2" className="text-[26px]">Respondents</PageTitle>
        {analysis.execution?.audience ? (
          <p className="text-[13px] leading-[1.45] text-graphite">
            {analysis.execution.audience.persona_ids.length} people were frozen when this ran
            {analysis.execution.audience.label ? `, from the audience "${analysis.execution.audience.label}"` : ''}. Later edits to that audience or to their profiles do not change this page.{' '}
            <Link to="/personas?view=people&took=any" className="font-medium text-signal-blue">Open them in Customers</Link>
          </p>
        ) : null}
        <Respondents analysis={analysis} metric={current} names={names} picked={personas} onPick={setPersonas} />
      </Card>

      <Disclosure title="Understanding your results">
        <div className="flex flex-col gap-4 text-[14px] leading-[1.5] text-graphite">
          {analysis.plan.statements ? (
            <div className="flex flex-col gap-1">
              <Eyebrow>The hypotheses, as registered</Eyebrow>
              <p><span className="font-semibold text-ink-black">Null: </span>{analysis.plan.statements.null}</p>
              <p><span className="font-semibold text-ink-black">Alternative: </span>{analysis.plan.statements.alternative}</p>
            </div>
          ) : null}
          <div className="flex flex-col gap-1">
            <Eyebrow>Why this test</Eyebrow>
            <p>{whyThisTest(current.comparison)}</p>
            <p>{analysis.hypothesis_result.statement}</p>
          </div>
          {analysis.objective_caveat ? (
            <div className="flex flex-col gap-1">
              <Eyebrow>About this objective</Eyebrow>
              <p>{analysis.objective_caveat}</p>
            </div>
          ) : null}
          {analysis.execution?.vision_note ? (
            <div className="flex flex-col gap-1">
              <Eyebrow>About the images</Eyebrow>
              <p>{analysis.execution.vision_note}</p>
            </div>
          ) : null}
          <div className="flex flex-col gap-2">
            <Eyebrow>Terms</Eyebrow>
            <dl className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {GLOSSARY.map((item) => (
                <div key={item.term} className="rounded-[12px] bg-ash-mist px-3 py-2">
                  <dt className="text-[13px] font-semibold text-ink-black">{item.term}</dt>
                  <dd className="text-[13px] leading-[1.45]">{item.meaning}</dd>
                </div>
              ))}
            </dl>
          </div>
          <p className="text-[12px] text-smoke">{analysis.validation.note}</p>
        </div>
      </Disclosure>
    </div>
  );
}

// ------------------------------------------------------------------- page

export default function ExperimentDetail() {
  const { id } = useParams<{ id: string }>();
  const experiment = useExperiment(id ?? null);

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
  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-2">
              <PageTitle>{data.name || 'Experiment'}</PageTitle>
              <StatusBadge status={data.status} />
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
            {data.markdown ? (
              <a href={exportUrls.experiment(data.id)}>
                <PillButton variant="ghost">Download the report (Word)</PillButton>
              </a>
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
        {data.status === 'complete' && data.result ? <Dashboard experimentId={data.id} registered={data.result} /> : null}
        {data.status === 'complete' && !data.result ? <ErrorState message="The run finished but no analysis was stored." /> : null}
        {data.markdown ? (
          <Disclosure title="The written report">
            <Markdown demoteHeadings>{data.markdown}</Markdown>
          </Disclosure>
        ) : null}
      </div>
    </PageShell>
  );
}
