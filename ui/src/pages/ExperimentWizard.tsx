import { useEffect, useMemo, useState, type ChangeEvent, type ReactNode } from 'react';
import { Eye, Heart, Layers, MousePointerClick, Play, ShoppingBag, Target, Users, Wallet, type LucideIcon } from 'lucide-react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  Badge,
  Card,
  ErrorState,
  Explain,
  Eyebrow,
  FilterPill,
  PageShell,
  PageTitle,
  PillButton,
  SelectInput,
  Skeleton,
  TextArea,
  TextInput,
} from '../components/ui';
import { cn } from '../lib/cn';
import { formatMoney } from '../lib/explain';
import {
  useAudiences,
  useCompatibleSamples,
  useCreateExperiment,
  useCreateSample,
  useExperiment,
  useExperimentCatalogue,
  useRunEstimate,
  useRunExperiment,
  useSampleEstimate,
  useSamples,
  useUploadVariantImage,
  useUpdateExperiment,
} from '../lib/queries';
import {
  variantImageUrl,
  type CustomKpi,
  type Experiment,
  type ExperimentBody,
  type ExperimentCatalogue,
  type MeasureSpec,
  type ReuseMode,
} from '../lib/api';

const STEPS = ['Objective', 'Variants', 'Audience', 'Review and run'] as const;
const STEP_ICONS: LucideIcon[] = [Target, Layers, Users, Play];
// One icon per objective, so the choice reads at a glance.
const OBJECTIVE_ICONS: Record<string, LucideIcon> = {
  clicks: MousePointerClick,
  views: Play,
  impressions: Eye,
  interactions: Heart,
  conversions: ShoppingBag,
  profitability: Wallet,
};
const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];
const ALPHAS = [0.01, 0.05, 0.1];

interface VariantDraft {
  name: string;
  text: string;
  image_description: string;
  cost_per_mille: string;
}

interface Draft {
  name: string;
  objective: string;
  primary_metric: string;
  direction: string;
  alpha: number;
  threshold: string;
  kpis: CustomKpi[];
  values: Record<string, string>;
  kind: 'paired' | 'independent';
  variants: VariantDraft[];
  repeats: number;
  seed: number;
  source: 'sample' | 'active';
  size: number;
  calibration: string;
  angle: string;
  sample_id: string | null;
  // How a new sample treats people already in the project.
  reuse: ReuseMode;
  // Wizard-only: whether the audience is built here or picked from Customers.
  pick: 'build' | 'saved';
}

function emptyVariant(): VariantDraft {
  return { name: '', text: '', image_description: '', cost_per_mille: '' };
}

function fromExperiment(experiment: Experiment | undefined, catalogue: ExperimentCatalogue): Draft {
  const h = experiment?.hypothesis;
  const d = experiment?.design;
  const a = experiment?.audience;
  return {
    name: experiment?.name ?? '',
    objective: experiment?.objective ?? catalogue.objectives[0]?.key ?? 'clicks',
    primary_metric: h?.primary_metric ?? '',
    direction: h?.direction ?? 'two-sided',
    alpha: h?.alpha ?? 0.05,
    threshold: h?.threshold === null || h?.threshold === undefined ? '' : String(h.threshold),
    kpis: h?.kpis ?? [],
    values: Object.fromEntries(Object.entries(h?.values ?? {}).map(([k, v]) => [k, String(v)])),
    kind: d?.kind ?? 'paired',
    variants: d?.variants?.length
      ? d.variants.map((v) => ({
          name: v.name ?? '',
          text: v.text ?? '',
          image_description: v.image_description ?? '',
          cost_per_mille: v.cost_per_mille === null || v.cost_per_mille === undefined ? '' : String(v.cost_per_mille),
        }))
      : [emptyVariant(), emptyVariant()],
    repeats: d?.repeats ?? 1,
    seed: d?.seed ?? 0,
    source: a?.source === 'active' ? 'active' : 'sample',
    size: a?.size ?? catalogue.default_respondents,
    calibration: a?.calibration ?? 'none',
    angle: a?.angle ?? '',
    sample_id: a?.sample_id ?? null,
    reuse: 'none',
    pick: 'build',
  };
}

function toBody(draft: Draft, existing: Experiment | undefined): ExperimentBody {
  const number = (text: string): number | null => {
    const value = Number(text);
    return text.trim() === '' || Number.isNaN(value) ? null : value;
  };
  return {
    name: draft.name,
    objective: draft.objective,
    hypothesis: {
      primary_metric: draft.primary_metric || undefined,
      direction: draft.direction,
      alpha: draft.alpha,
      threshold: number(draft.threshold),
      kpis: draft.kpis,
      values: Object.fromEntries(
        Object.entries(draft.values)
          .map(([k, v]) => [k, number(v)] as const)
          .filter((pair): pair is readonly [string, number] => pair[1] !== null && pair[1] > 0),
      ),
    },
    design: {
      kind: draft.kind,
      repeats: draft.repeats,
      seed: draft.seed,
      variants: draft.variants.map((v, index) => ({
        letter: LETTERS[index],
        name: v.name,
        text: v.text,
        image_description: v.image_description,
        cost_per_mille: number(v.cost_per_mille),
        image: existing?.design.variants[index]?.image ?? null,
      })),
    },
    audience: {
      source: draft.source,
      size: draft.size,
      calibration: draft.calibration,
      angle: draft.angle.trim() || null,
      sample_id: draft.source === 'sample' ? draft.sample_id : null,
    },
  };
}

function Field({ label, hint, explain, children }: { label: string; hint?: string; explain?: Parameters<typeof Explain>[0]['topic']; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="inline-flex items-center gap-1"><Eyebrow>{label}</Eyebrow>{explain ? <Explain topic={explain} /> : null}</span>
      {children}
      {hint ? <span className="text-[12px] leading-[1.4] text-smoke">{hint}</span> : null}
    </label>
  );
}

function Heading({ children, explain }: { children: ReactNode; explain?: Parameters<typeof Explain>[0]['topic'] }) {
  return (
    <span className="inline-flex items-center gap-1">
      <Eyebrow>{children}</Eyebrow>
      {explain ? <Explain topic={explain} /> : null}
    </span>
  );
}

function Steps({ current, onPick, reachable }: { current: number; onPick: (step: number) => void; reachable: number }) {
  return (
    <ol className="flex flex-wrap gap-2" aria-label="Steps">
      {STEPS.map((label, index) => (
        <li key={label}>
          <FilterPill selected={index === current} disabled={index > reachable} onClick={() => onPick(index)} className="gap-1.5">
            {(() => { const Icon = STEP_ICONS[index]; return <Icon size={14} aria-hidden />; })()}
            {index + 1}. {label}
          </FilterPill>
        </li>
      ))}
    </ol>
  );
}

// ---------------------------------------------------------------- step one

function ObjectiveStep({
  draft,
  set,
  catalogue,
}: {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  catalogue: ExperimentCatalogue;
}) {
  const objective = catalogue.objectives.find((o) => o.key === draft.objective) ?? catalogue.objectives[0];
  const measures: MeasureSpec[] = [
    ...objective.measures.map((key) => catalogue.measures[key]).filter(Boolean),
    ...draft.kpis.map((k) => ({ key: k.key, label: k.label, type: k.type, scale: k.scale ?? null, question: k.question, unit: k.unit ?? 'outcomes', custom: true })),
  ];
  const primary = measures.find((m) => m.key === (draft.primary_metric || objective.primary)) ?? measures[0];
  const [kpi, setKpi] = useState<CustomKpi>({ key: '', label: '', type: 'binary', question: '', scale: [1, 5], unit: '' });
  const binaryMeasures = measures.filter((m) => m.type === 'binary');

  function addKpi() {
    const key = kpi.label.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
    if (!key || !kpi.question.trim()) return;
    const next: CustomKpi = {
      key,
      label: kpi.label.trim(),
      type: kpi.type,
      question: kpi.question.trim(),
      scale: kpi.type === 'continuous' ? kpi.scale ?? [1, 5] : null,
      unit: kpi.unit?.trim() || undefined,
    };
    set({ kpis: [...draft.kpis.filter((k) => k.key !== key), next] });
    setKpi({ key: '', label: '', type: 'binary', question: '', scale: [1, 5], unit: '' });
  }

  return (
    <div className="flex flex-col gap-6">
      <Field label="Name" hint="Something you will recognise in a month.">
        <TextInput value={draft.name} onChange={(e) => set({ name: e.target.value })} placeholder="Spring hook test" />
      </Field>
      <div className="flex flex-col gap-2">
        <Heading explain="objective">Objective</Heading>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
          {catalogue.objectives.map((o) => {
            const Icon = OBJECTIVE_ICONS[o.key] ?? Target;
            const on = o.key === draft.objective;
            return (
              <button
                key={o.key}
                type="button"
                aria-pressed={on}
                onClick={() => set({ objective: o.key, primary_metric: o.primary })}
                className={cn(
                  'flex flex-col gap-2 rounded-[14px] px-4 py-3 text-left ring-1 transition-colors',
                  on ? 'bg-ink-black text-paper-white ring-ink-black' : 'bg-paper-white text-ink-black ring-ink-black/15 hover:ring-ink-black/40',
                )}
              >
                <span className={cn('inline-flex h-8 w-8 items-center justify-center rounded-full', on ? 'bg-paper-white/15' : 'bg-ash-mist')}>
                  <Icon size={16} aria-hidden />
                </span>
                <span className="text-[15px] font-semibold">{o.label}</span>
                <span className={cn('text-[12px] leading-[1.4]', on ? 'text-paper-white/80' : 'text-graphite')}>{o.description}</span>
              </button>
            );
          })}
        </div>
        {objective.caveat ? <p className="text-[12px] leading-[1.45] text-smoke">{objective.caveat}</p> : null}
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Primary metric" explain="primary_metric">
          <SelectInput value={primary?.key ?? ''} onChange={(e) => set({ primary_metric: e.target.value })}>
            {measures.map((m) => (
              <option key={m.key} value={m.key}>
                {m.label}
              </option>
            ))}
          </SelectInput>
        </Field>
        <Field label="Direction" explain="direction">
          <SelectInput value={draft.direction} onChange={(e) => set({ direction: e.target.value })}>
            <option value="two-sided">Any difference (two-sided)</option>
            <option value="greater">A specific variant does better (one-sided)</option>
          </SelectInput>
        </Field>
        <Field label="Alpha" explain="alpha" hint="0.05 is the convention.">
          <SelectInput value={String(draft.alpha)} onChange={(e) => set({ alpha: Number(e.target.value) })}>
            {ALPHAS.map((a) => (
              <option key={a} value={String(a)}>
                {a}
              </option>
            ))}
          </SelectInput>
        </Field>
        <Field
          label="Smallest difference that matters"
          explain="threshold"
          hint={primary?.type === 'binary' ? 'As a share, e.g. 0.05 for five percentage points. Optional.' : `In ${primary?.label ?? 'metric'} units. Optional.`}
        >
          <TextInput inputMode="decimal" value={draft.threshold} onChange={(e) => set({ threshold: e.target.value })} placeholder="optional" />
        </Field>
      </div>
      {binaryMeasures.length ? (
        <div className="flex flex-col gap-2">
          <Heading explain="values">What an outcome is worth (optional)</Heading>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {binaryMeasures.map((m) => (
              <Field key={m.key} label={m.label}>
                <TextInput
                  inputMode="decimal"
                  value={draft.values[m.key] ?? ''}
                  onChange={(e) => set({ values: { ...draft.values, [m.key]: e.target.value } })}
                  placeholder="$ per outcome"
                />
              </Field>
            ))}
          </div>
        </div>
      ) : null}
      <Card radius={22} glow={false} className="flex flex-col gap-3 bg-ash-mist">
        <Heading explain="custom_kpi">Add your own KPI</Heading>
        {draft.kpis.length ? (
          <ul className="flex flex-wrap gap-2">
            {draft.kpis.map((k) => (
              <li key={k.key}>
                <Badge variant="blue-tint">
                  {k.label} ({k.type === 'binary' ? 'yes/no' : `${k.scale?.[0]} to ${k.scale?.[1]}`})
                  <button type="button" className="ml-2 text-smoke hover:text-ink-black" onClick={() => set({ kpis: draft.kpis.filter((x) => x.key !== k.key) })} aria-label={`Remove ${k.label}`}>
                    ×
                  </button>
                </Badge>
              </li>
            ))}
          </ul>
        ) : null}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <TextInput value={kpi.label} onChange={(e) => setKpi({ ...kpi, label: e.target.value })} placeholder="Label, e.g. Would sign up" />
          <SelectInput value={kpi.type} onChange={(e) => setKpi({ ...kpi, type: e.target.value as CustomKpi['type'] })}>
            <option value="binary">Yes or no</option>
            <option value="continuous">Scale</option>
          </SelectInput>
          <TextInput className="md:col-span-2" value={kpi.question} onChange={(e) => setKpi({ ...kpi, question: e.target.value })} placeholder="The question each respondent answers" />
          {kpi.type === 'continuous' ? (
            <div className="flex gap-2">
              <TextInput inputMode="numeric" value={String(kpi.scale?.[0] ?? 1)} onChange={(e) => setKpi({ ...kpi, scale: [Number(e.target.value) || 0, kpi.scale?.[1] ?? 5] })} placeholder="from" />
              <TextInput inputMode="numeric" value={String(kpi.scale?.[1] ?? 5)} onChange={(e) => setKpi({ ...kpi, scale: [kpi.scale?.[0] ?? 1, Number(e.target.value) || 5] })} placeholder="to" />
            </div>
          ) : (
            <TextInput value={kpi.unit ?? ''} onChange={(e) => setKpi({ ...kpi, unit: e.target.value })} placeholder="Unit, e.g. sign-ups (optional)" />
          )}
        </div>
        <div className="flex justify-end">
          <PillButton variant="ghost" onClick={addKpi} disabled={!kpi.label.trim() || !kpi.question.trim()}>
            Add KPI
          </PillButton>
        </div>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- step two

function VariantsStep({
  draft,
  set,
  catalogue,
  experiment,
}: {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  catalogue: ExperimentCatalogue;
  experiment: Experiment | undefined;
}) {
  const upload = useUploadVariantImage(experiment?.id ?? '');
  function patchVariant(index: number, patch: Partial<VariantDraft>) {
    set({ variants: draft.variants.map((v, i) => (i === index ? { ...v, ...patch } : v)) });
  }
  function onFile(index: number, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !experiment) return;
    upload.mutate({ letter: LETTERS[index], file });
    event.target.value = '';
  }
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Heading explain="design">Design</Heading>
        <div className="flex flex-wrap gap-2">
          <FilterPill selected={draft.kind === 'paired'} onClick={() => set({ kind: 'paired' })}>
            Everyone judges every variant
          </FilterPill>
          <FilterPill selected={draft.kind === 'independent'} onClick={() => set({ kind: 'independent' })}>
            Each person judges one variant
          </FilterPill>
        </div>
        <p className="text-[12px] leading-[1.45] text-smoke">
          {draft.kind === 'paired' ? 'Own session per variant, shuffled order, fewer people needed.' : 'Even split across variants, like a classic split test, bigger sample needed.'}
        </p>
      </div>
      <div className="flex flex-col gap-4">
        <Heading explain="variants">Variants</Heading>
        {draft.variants.map((variant, index) => {
          const letter = LETTERS[index];
          const stored = experiment?.design.variants[index]?.image;
          return (
            <Card key={letter} radius={22} className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <span className="text-[15px] font-semibold text-ink-black">Variant {letter}</span>
                {draft.variants.length > catalogue.min_variants ? (
                  <button type="button" className="text-[12px] text-smoke hover:text-ink-black" onClick={() => set({ variants: draft.variants.filter((_, i) => i !== index) })}>
                    Remove
                  </button>
                ) : null}
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <Field label="Name">
                  <TextInput value={variant.name} onChange={(e) => patchVariant(index, { name: e.target.value })} placeholder={`Variant ${letter}`} />
                </Field>
                <Field label="Cost per 1,000 exposures (optional)">
                  <TextInput inputMode="decimal" value={variant.cost_per_mille} onChange={(e) => patchVariant(index, { cost_per_mille: e.target.value })} placeholder="$" />
                </Field>
              </div>
              <Field label="Copy" hint="Exactly as a customer would read it.">
                <TextArea rows={3} value={variant.text} onChange={(e) => patchVariant(index, { text: e.target.value })} />
              </Field>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-[160px_1fr]">
                <div className="flex flex-col gap-2">
                  <Heading explain="images">Image</Heading>
                  {stored && experiment ? (
                    <img
                      src={`${variantImageUrl(experiment.id, letter)}?v=${encodeURIComponent(experiment.updated_at)}`}
                      alt={variant.image_description || `Variant ${letter} creative`}
                      className="h-[120px] w-[160px] rounded-[12px] object-cover shadow-hairline"
                    />
                  ) : (
                    <div className="flex h-[120px] w-[160px] items-center justify-center rounded-[12px] bg-ash-mist text-[12px] text-smoke">No image</div>
                  )}
                  <label className="text-[12px] text-signal-blue">
                    <input type="file" accept="image/png,image/jpeg,image/webp,image/gif" className="hidden" onChange={(e) => onFile(index, e)} disabled={!experiment || upload.isPending} />
                    <span className={cn('cursor-pointer', !experiment && 'cursor-not-allowed opacity-50')}>{experiment ? (stored ? 'Replace image' : 'Upload image') : 'Save the objective first to add images'}</span>
                  </label>
                </div>
                <Field label="Describe the image">
                  <TextArea rows={3} value={variant.image_description} onChange={(e) => patchVariant(index, { image_description: e.target.value })} placeholder="A woman on a beach holding the bottle, warm light" />
                </Field>
              </div>
            </Card>
          );
        })}
        {upload.isError ? <ErrorState className="py-0" message={upload.error.message} /> : null}
        {draft.variants.length < catalogue.max_variants ? (
          <div>
            <PillButton variant="ghost" onClick={() => set({ variants: [...draft.variants, emptyVariant()] })}>
              Add variant {LETTERS[draft.variants.length]}
            </PillButton>
          </div>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Repeats per respondent" explain="repeats">
          <SelectInput value={String(draft.repeats)} onChange={(e) => set({ repeats: Number(e.target.value) })}>
            {Array.from({ length: catalogue.max_repeats }, (_, i) => i + 1).map((n) => (
              <option key={n} value={String(n)}>
                {n}
              </option>
            ))}
          </SelectInput>
        </Field>
        <Field label="Seed" explain="seed">
          <TextInput inputMode="numeric" value={String(draft.seed)} onChange={(e) => set({ seed: Number(e.target.value) || 0 })} />
        </Field>
      </div>
    </div>
  );
}

// -------------------------------------------------------------- step three

function AudienceStep({
  draft,
  set,
  catalogue,
}: {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  catalogue: ExperimentCatalogue;
}) {
  const navigate = useNavigate();
  const [custom, setCustom] = useState(!catalogue.sample_presets.includes(draft.size));
  const angle = draft.angle.trim() || null;
  const estimate = useSampleEstimate(draft.size, draft.calibration, draft.reuse);
  const compatible = useCompatibleSamples(draft.size, draft.calibration, angle);
  const samples = useSamples();
  const audiences = useAudiences();
  const create = useCreateSample();
  const chosen = samples.data?.find((s) => s.id === draft.sample_id) ?? null;
  const savedSets = (audiences.data ?? []).filter((a) => a.kind === 'saved' && a.status === 'ready');
  // An experiment reopened with a saved set chosen lands on the saved tab.
  const chosenSaved = chosen?.kind === 'saved';
  const pick = draft.pick === 'build' && chosenSaved ? 'saved' : draft.pick;
  const building = draft.source === 'sample' && pick === 'build';
  const picking = draft.source === 'sample' && pick === 'saved';
  const reuseInfo = estimate.data?.reuse;

  function build() {
    create.mutate(
      {
        label: draft.name ? `${draft.name} audience` : 'Audience',
        size: draft.size,
        calibration: draft.calibration,
        angle,
        segments: [],
        reuse: draft.reuse,
      },
      { onSuccess: ({ sample }) => set({ sample_id: sample.id }) },
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Heading explain="audience">Who answers</Heading>
        <div className="flex flex-wrap gap-2">
          <FilterPill selected={building} onClick={() => set({ source: 'sample', pick: 'build', sample_id: chosenSaved ? null : draft.sample_id })}>
            Build a synthetic sample
          </FilterPill>
          <FilterPill selected={picking} onClick={() => set({ source: 'sample', pick: 'saved' })}>
            Pick a saved audience
          </FilterPill>
          <FilterPill selected={draft.source === 'active'} onClick={() => set({ source: 'active', sample_id: null })}>
            Use the active personas
          </FilterPill>
        </div>
        <p className="text-[12px] leading-[1.45] text-smoke">
          {building
            ? `At least ${catalogue.min_respondents} respondents built from the research, spread across the segments.`
            : picking
              ? 'A set assembled in Customers. The run freezes its own copy of who took part.'
              : `The personas already in the Agora, if there are at least ${catalogue.min_respondents}.`}
        </p>
      </div>
      {picking ? (
        <div className="flex flex-col gap-3">
          {savedSets.length === 0 ? (
            <Card radius={22} glow={false} className="flex flex-wrap items-center justify-between gap-3 bg-ash-mist">
              <span className="text-[14px] text-graphite">No saved audiences yet. Build one from a segment or by hand in Customers.</span>
              <PillButton variant="ghost" onClick={() => navigate('/personas?view=audiences')}>Open Customers</PillButton>
            </Card>
          ) : (
            <div className="flex flex-col gap-2">
              {savedSets.map((a) => {
                const enough = a.present >= catalogue.min_respondents;
                return (
                  <Card
                    key={a.id}
                    radius={22}
                    interactive={enough}
                    glow={false}
                    role={enough ? 'button' : undefined}
                    tabIndex={enough ? 0 : undefined}
                    aria-pressed={draft.sample_id === a.id}
                    onClick={enough ? () => set({ sample_id: a.id, size: a.present }) : undefined}
                    className={cn('flex flex-wrap items-center justify-between gap-3', draft.sample_id === a.id && 'shadow-glow', !enough && 'opacity-60')}
                  >
                    <div className="flex min-w-0 flex-col">
                      <span className="text-[15px] font-medium text-ink-black">{a.label}</span>
                      <span className="text-[12px] text-smoke">
                        {a.present} people · calibration {a.calibration}
                        {a.used_by.length ? ` · used by ${a.used_by.length} experiment${a.used_by.length === 1 ? '' : 's'}` : ''}
                        {!enough ? ` · needs at least ${catalogue.min_respondents}` : ''}
                      </span>
                    </div>
                    {draft.sample_id === a.id ? <Badge variant="blue-tint">Chosen</Badge> : null}
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      ) : null}
      {building ? (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Heading explain="sample_size">Respondents</Heading>
              <div className="flex flex-wrap items-center gap-2">
                {catalogue.sample_presets.map((n) => (
                  <FilterPill key={n} selected={!custom && draft.size === n} onClick={() => { setCustom(false); set({ size: n }); }}>
                    {n}
                  </FilterPill>
                ))}
                <FilterPill selected={custom} onClick={() => setCustom(true)}>
                  Custom
                </FilterPill>
                {custom ? (
                  <TextInput className="max-w-[120px]" inputMode="numeric" value={String(draft.size)} onChange={(e) => set({ size: Math.max(catalogue.min_respondents, Number(e.target.value) || catalogue.min_respondents) })} />
                ) : null}
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <Heading explain="calibration">Calibration</Heading>
              <div className="flex flex-wrap gap-2">
                {catalogue.calibration_modes.map((mode) => (
                  <FilterPill key={mode} selected={draft.calibration === mode} onClick={() => set({ calibration: mode })}>
                    {mode === 'none' ? 'None (cheapest)' : mode === 'light' ? 'Light' : 'Full'}
                  </FilterPill>
                ))}
              </div>
              <span className="text-[12px] leading-[1.4] text-smoke">Light and full cost credits.</span>
            </div>
          </div>
          <Field label="Angle (optional)" explain="angle" hint="e.g. gifting season">
            <TextInput value={draft.angle} onChange={(e) => set({ angle: e.target.value })} />
          </Field>
          <div className="flex flex-col gap-2">
            <Heading explain="reuse">People already in the project</Heading>
            <div className="flex flex-wrap gap-2">
              {(['none', 'prefer', 'only'] as ReuseMode[]).map((mode) => (
                <FilterPill key={mode} selected={draft.reuse === mode} onClick={() => set({ reuse: mode })}>
                  {mode === 'none' ? 'Build everyone fresh' : mode === 'prefer' ? 'Reuse, then top up' : 'Existing people only'}
                </FilterPill>
              ))}
            </div>
            <span className="text-[12px] leading-[1.4] text-smoke">
              {draft.reuse === 'none'
                ? 'A new set of people, checked against everyone already here.'
                : reuseInfo
                  ? `${reuseInfo.compatible ?? reuseInfo.reused} compatible ${reuseInfo.compatible === 1 ? 'person' : 'people'} match this brief and calibration. ${reuseInfo.reused} would be reused${draft.reuse === 'prefer' ? ` and ${reuseInfo.to_generate} built new` : reuseInfo.reused < draft.size ? `, which is fewer than the ${draft.size} asked for` : ''}.`
                  : 'Counting compatible people...'}
            </span>
          </div>
          {compatible.data?.length ? (
            <div className="flex flex-col gap-2">
              <Eyebrow>Reuse a compatible sample</Eyebrow>
              <div className="flex flex-wrap gap-2">
                {compatible.data.map((s) => (
                  <FilterPill key={s.id} selected={draft.sample_id === s.id} onClick={() => set({ sample_id: s.id })}>
                    {s.label || s.id} · {s.count} people · {s.calibration}
                  </FilterPill>
                ))}
              </div>
            </div>
          ) : null}
          <Card radius={22} glow={false} className="flex flex-col gap-3 bg-ash-mist">
            {chosen ? (
              <p className="text-[14px] text-ink-black">
                <span className="font-semibold">Chosen sample:</span> {chosen.label || chosen.id}, {chosen.count} of {chosen.size} people,{' '}
                {chosen.status === 'ready' ? 'ready.' : chosen.status === 'building' ? 'still building...' : 'failed to build.'}
              </p>
            ) : (
              <p className="text-[14px] text-graphite">No sample chosen yet. Build one or pick a compatible one above.</p>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-[13px] text-graphite">
                {draft.reuse === 'only'
                  ? `Using ${estimate.data?.reused ?? '…'} existing people costs no model calls.`
                  : `Building ${estimate.data ? estimate.data.size - estimate.data.reused : draft.size} respondents takes about ${estimate.data?.calls ?? '…'} model calls, roughly ${estimate.data?.usd === null || estimate.data?.usd === undefined ? 'an unknown amount' : formatMoney(estimate.data.usd, 2)} at list prices${estimate.data ? ` as of ${estimate.data.as_of}` : ''}.`}
              </span>
              <PillButton variant="primary" onClick={build} disabled={create.isPending || chosen?.status === 'building'}>
                {create.isPending ? 'Starting...' : 'Build a new sample'}
              </PillButton>
            </div>
            {create.isError ? <ErrorState className="py-0" message={create.error.message} /> : null}
          </Card>
        </>
      ) : null}
    </div>
  );
}

// --------------------------------------------------------------- step four

function ReviewStep({ experiment, onRun, running, error }: { experiment: Experiment; onRun: () => void; running: boolean; error: string | null }) {
  const estimate = useRunEstimate(experiment.id);
  const data = estimate.data;
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card radius={22} className="flex flex-col gap-1">
          <Heading explain="sessions">Sessions</Heading>
          <span className="text-[30px] font-semibold tabular-nums text-ink-black">{data?.calls ?? '…'}</span>
          <span className="text-[12px] text-smoke">{data?.respondents ?? '…'} respondents × {experiment.design.variants.length} variants{experiment.design.repeats > 1 ? ` × ${experiment.design.repeats} repeats` : ''}</span>
        </Card>
        <Card radius={22} className="flex flex-col gap-1">
          <Eyebrow>Estimated cost</Eyebrow>
          <span className="text-[30px] font-semibold tabular-nums text-ink-black">{data ? (data.usd === null ? 'n/a' : formatMoney(data.usd, 2)) : '…'}</span>
          <span className="text-[12px] text-smoke">{data ? `List prices as of ${data.as_of}` : ''}</span>
        </Card>
        <Card radius={22} className="flex flex-col gap-1">
          <Heading explain="images">Images</Heading>
          <span className="text-[18px] font-semibold text-ink-black">{data ? (data.has_images ? (data.vision ? 'Shown to the model' : 'Described in text') : 'None attached') : '…'}</span>
          <span className="text-[12px] text-smoke">{data?.has_images && !data.vision ? 'This backend cannot see pictures; the report will say so.' : ''}</span>
        </Card>
      </div>
      {data?.problems.length ? (
        <Card radius={22} glow={false} className="bg-ash-mist">
          <Eyebrow>Before you can run</Eyebrow>
          <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-[14px] text-ink-black">
            {data.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Card>
      ) : null}
      <p className="inline-flex flex-wrap items-center gap-1 text-[13px] leading-[1.5] text-graphite">
        Once it runs, the plan is frozen and every later filter is labelled exploratory. <Explain topic="frozen" />
      </p>
      {error ? <ErrorState className="py-0" message={error} /> : null}
      <div className="flex items-center justify-end gap-3">
        <span className="text-[12px] text-smoke">Uses AI credits.</span>
        <PillButton variant="primary" disabled={!data?.ready || running} onClick={onRun}>
          {running ? 'Starting...' : 'Run the experiment'}
        </PillButton>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------- wizard

export default function ExperimentWizard() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const step = Math.min(STEPS.length - 1, Math.max(0, Number(params.get('step') ?? 0) || 0));
  const catalogue = useExperimentCatalogue();
  const existing = useExperiment(id ?? null);
  const create = useCreateExperiment();
  const update = useUpdateExperiment(id ?? '');
  const run = useRunExperiment(id ?? '');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (draft || !catalogue.data) return;
    if (id && !existing.data) return;
    setDraft(fromExperiment(existing.data, catalogue.data));
  }, [draft, catalogue.data, existing.data, id]);

  const set = (patch: Partial<Draft>) => setDraft((now) => (now ? { ...now, ...patch } : now));
  const names = useMemo(() => draft?.variants.map((v, i) => v.name || LETTERS[i]) ?? [], [draft]);

  if (catalogue.isLoading || (id && existing.isLoading) || !draft) {
    return (
      <PageShell>
        <Skeleton className="h-64 w-full" radius={26} />
      </PageShell>
    );
  }
  if (catalogue.isError || existing.isError) {
    return (
      <PageShell>
        <ErrorState message="The experiment could not be loaded. Check that the Agora backend is running, then try again." onRetry={() => void (catalogue.isError ? catalogue.refetch() : existing.refetch())} />
      </PageShell>
    );
  }
  if (existing.data && existing.data.status !== 'draft') {
    navigate(`/vera/experiments/${existing.data.id}`, { replace: true });
    return null;
  }

  const cat = catalogue.data!;
  const saving = create.isPending || update.isPending;

  function goTo(next: number) {
    setParams({ step: String(next) }, { replace: true });
  }

  function saveThen(next: number) {
    if (!draft) return;
    setSaveError(null);
    const body = toBody(draft, existing.data);
    const onError = (error: Error) => setSaveError(error.message);
    if (id) {
      update.mutate(body, { onSuccess: () => goTo(next), onError });
    } else {
      create.mutate(body, {
        onSuccess: (experiment) => navigate(`/vera/experiments/${experiment.id}/edit?step=${next}`, { replace: true }),
        onError,
      });
    }
  }

  function startRun() {
    if (!id) return;
    setSaveError(null);
    run.mutate(undefined, {
      onSuccess: () => navigate(`/vera/experiments/${id}`),
      onError: (error) => setSaveError(error.message),
    });
  }

  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[920px] flex-col gap-6">
        <div className="flex flex-col gap-2">
          <PageTitle>{draft.name || 'New experiment'}</PageTitle>
          <p className="text-[15px] leading-[1.5] tracking-[-0.3px] text-smoke">
            {step === 0 && 'Say what you want more of and what you expect to happen.'}
            {step === 1 && `Build the ${names.length} things you are comparing.`}
            {step === 2 && 'Choose who answers.'}
            {step === 3 && 'Check the cost, then run it.'}
          </p>
        </div>
        <Steps current={step} onPick={goTo} reachable={id ? STEPS.length - 1 : 0} />
        <Card radius={26}>
          {step === 0 ? <ObjectiveStep draft={draft} set={set} catalogue={cat} /> : null}
          {step === 1 ? <VariantsStep draft={draft} set={set} catalogue={cat} experiment={existing.data} /> : null}
          {step === 2 ? <AudienceStep draft={draft} set={set} catalogue={cat} /> : null}
          {step === 3 && existing.data ? <ReviewStep experiment={existing.data} onRun={startRun} running={run.isPending} error={saveError} /> : null}
          {step !== 3 ? (
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-ash-mist pt-4">
              <div className="flex flex-col gap-1">
                {existing.data?.problems.length ? (
                  <span className="text-[12px] text-smoke">{existing.data.problems.length} thing{existing.data.problems.length === 1 ? '' : 's'} to fix before running: {existing.data.problems[0]}</span>
                ) : null}
                {saveError ? <span className="text-[13px] text-ink-black">{saveError}</span> : null}
              </div>
              <div className="flex gap-2">
                {step > 0 ? (
                  <PillButton variant="ghost" onClick={() => goTo(step - 1)} disabled={saving}>
                    Back
                  </PillButton>
                ) : null}
                <PillButton variant="primary" onClick={() => saveThen(step + 1)} disabled={saving || (step === 0 && !draft.name.trim())}>
                  {saving ? 'Saving...' : 'Save and continue'}
                </PillButton>
              </div>
            </div>
          ) : (
            <div className="mt-6 flex justify-start border-t border-ash-mist pt-4">
              <PillButton variant="ghost" onClick={() => goTo(2)} disabled={run.isPending}>
                Back
              </PillButton>
            </div>
          )}
        </Card>
      </div>
    </PageShell>
  );
}
