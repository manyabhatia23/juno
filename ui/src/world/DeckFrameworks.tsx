// Slides for the frameworks beyond SWOT and PESTLE (five forces, brand maps,
// Ansoff, BCG), and Athena's offer to draft the ones a project is missing.

import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { cn } from '../lib/cn';
import type { DeckSlide } from '../lib/api';
import { keys, useCreateJob, useJob } from '../lib/queries';
import { FitArea } from './FitArea';

const INTENSITY: Record<string, { label: string; level: number }> = {
  low: { label: 'Low', level: 1 },
  medium: { label: 'Medium', level: 2 },
  high: { label: 'High', level: 3 },
  unclear: { label: 'Unclear', level: 0 },
};

function Forces({ slide }: { slide: DeckSlide }) {
  return (
    <div className="grid grid-cols-3 gap-5">
      {(slide.forces ?? []).filter((force) => force.items.length).map((force) => {
        const intensity = INTENSITY[force.intensity] ?? INTENSITY.unclear;
        return (
          <div key={force.name} className="flex flex-col gap-3 rounded-[18px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-6 py-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-[21px] font-bold text-ink-black">{force.name}</h3>
              {intensity.level ? <span className="flex items-center gap-1" title={`Intensity: ${intensity.label}`}>
                {[1, 2, 3].map((n) => (
                  <span
                    key={n}
                    className={cn(
                      'h-3 w-6 rounded-[2px]',
                      n <= intensity.level ? 'bg-[var(--brand-fill,#1d3f6e)]' : 'bg-ink-black/10',
                    )}
                  />
                ))}
                <span className="ml-1.5 text-[15px] text-smoke">{intensity.label}</span>
              </span> : null}
            </div>
            {force.items.map((item) => (
              <p key={item} className="text-[17px] leading-[1.45] text-graphite">
                {item}
              </p>
            ))}
          </div>
        );
      })}
    </div>
  );
}

/** "Low price to High price" → ["Low price", "High price"]; else the axis name twice. */
function axisEnds(axis: string | undefined): [string, string, string] {
  const text = (axis ?? '').trim();
  const m = /^(.*?)\s+(?:to|→|-|–|vs\.?)\s+(.*)$/i.exec(text);
  if (m) return [m[1], m[2], text];
  return ['Low', 'High', text];
}

/** Break a long axis label near its middle so two labels never run into each other. */
function twoLines(text: string): string[] {
  if (text.length <= 18) return [text];
  const words = text.split(' ');
  let first = '';
  while (words.length > 1 && first.length < text.length / 2) first = `${first} ${words.shift()}`.trim();
  return [first, words.join(' ')];
}

interface Placed {
  x: number;
  y: number;
  anchor: 'start' | 'end';
}

/** Put each label beside its dot, flipping and nudging so none overlap. */
function placeLabels(dots: { x: number; y: number; label: string }[], width: number): Placed[] {
  const placed: { x: number; y: number; w: number; anchor: 'start' | 'end' }[] = [];
  const charW = 7.4;
  return dots.map((d) => {
    const w = d.label.length * charW;
    const anchor: 'start' | 'end' = d.x + 14 + w > width - 8 ? 'end' : 'start';
    let y = d.y + 4;
    const left = (a: { x: number; w: number; anchor: string }) => (a.anchor === 'start' ? a.x : a.x - a.w);
    const x = anchor === 'start' ? d.x + 13 : d.x - 13;
    for (let step = 0; step < 12; step += 1) {
      const clash = placed.find(
        (p) => Math.abs(p.y - y) < 16 && left(p) < left({ x, w, anchor }) + w && left({ x, w, anchor }) < left(p) + p.w,
      );
      if (!clash) break;
      y = clash.y + (step % 2 === 0 ? 17 : -17);
    }
    placed.push({ x, y, w, anchor });
    return { x, y, anchor };
  });
}

/**
 * Push marks that sit on top of each other apart (a few rounds of gentle
 * repulsion), keeping each one's true spot as tx/ty so a thin line can lead
 * back to it. Two brands at 0.84 and 0.85 should both be readable.
 */
function spread<T extends { x: number; y: number }>(
  dots: T[],
  gap: number,
  box: { x0: number; x1: number; y0: number; y1: number },
): T[] {
  const out = dots.map((d) => ({ ...d }));
  for (let round = 0; round < 60; round += 1) {
    let moved = false;
    for (let i = 0; i < out.length; i += 1) {
      for (let j = i + 1; j < out.length; j += 1) {
        const a = out[i];
        const b = out[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let dist = Math.hypot(dx, dy);
        if (dist >= gap) continue;
        if (dist < 0.01) {
          dx = 1;
          dy = 0.4 * (j % 2 ? 1 : -1);
          dist = Math.hypot(dx, dy);
        }
        const push = (gap - dist) / 2;
        a.x -= (dx / dist) * push;
        a.y -= (dy / dist) * push;
        b.x += (dx / dist) * push;
        b.y += (dy / dist) * push;
        moved = true;
      }
    }
    for (const d of out) {
      d.x = Math.min(box.x1, Math.max(box.x0, d.x));
      d.y = Math.min(box.y1, Math.max(box.y0, d.y));
    }
    if (!moved) break;
  }
  return out;
}

/** A labelled scatter: brand map (0–1 axes) or BCG (share × growth). */
function Scatter({ slide, stacked = false }: { slide: DeckSlide; stacked?: boolean }) {
  const points = slide.points ?? [];
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const unit = xs.every((x) => x >= 0 && x <= 1) && ys.every((y) => y >= 0 && y <= 1);
  const [x0, x1] = unit ? [0, 1] : [Math.min(0, ...xs), Math.max(...xs) * 1.15 || 1];
  const [y0, y1] = unit ? [0, 1] : [Math.min(0, ...ys), Math.max(...ys) * 1.15 || 1];
  const W = 760;
  const H = stacked ? 420 : 350;
  // The plot frame: room on the left for the y-axis words, below for the x-axis words.
  const L = 58;
  const R = 12;
  const T = 10;
  const B = 40;
  // Marks sit inside an inner margin so logos and labels never cross the frame.
  const inner = 44;
  const sx = (x: number) => L + inner + ((x - x0) / (x1 - x0 || 1)) * (W - L - R - inner * 2);
  const sy = (y: number) => H - B - inner - ((y - y0) / (y1 - y0 || 1)) * (H - T - B - inner * 2);
  const [hover, setHover] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [xLow, xHigh, xName] = axisEnds(slide.x_axis);
  const [yLow, yHigh, yName] = axisEnds(slide.y_axis);
  const own = (label: string) =>
    !!slide.highlight && label.toLowerCase().replace(/[^a-z0-9]/g, '') === slide.highlight.toLowerCase().replace(/[^a-z0-9]/g, '');
  const hasLogos = !!slide.logos && Object.keys(slide.logos).length > 0;
  const dots = spread(
    points.map((p) => ({ ...p, x: sx(p.x), y: sy(p.y), tx: sx(p.x), ty: sy(p.y), raw: p })),
    hasLogos ? 86 : 26,
    { x0: L + 26, x1: W - R - 26, y0: T + 26, y1: H - B - 36 },
  );
  const labels = placeLabels(dots, W);
  const reasons = slide.reasons && Object.keys(slide.reasons).length ? slide.reasons : null;
  const toggle = (label: string) => setPicked((now) => (now === label ? null : label));
  const midX = L + (W - L - R) / 2;
  const midY = T + (H - T - B) / 2;
  const reasonList = reasons ? (
    <ul className={cn('flex flex-col gap-1.5', stacked && 'sm:grid sm:grid-cols-2 sm:gap-x-4')}>
      {points.map((p) =>
        reasons[p.label] ? (
          <li key={p.label}>
            <button
              type="button"
              onClick={() => toggle(p.label)}
              className={cn(
                'flex w-full gap-2.5 rounded-[10px] px-2 py-1.5 text-left transition-colors',
                picked === p.label ? 'bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_10%,white)]' : 'hover:bg-ink-black/4',
              )}
            >
              {slide.logos?.[p.label] ? (
                <img src={slide.logos[p.label]} alt="" className="mt-0.5 h-6 w-6 shrink-0 object-contain" />
              ) : (
                <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-graphite" />
              )}
              <span className="min-w-0 text-[14px] leading-[1.4] text-graphite">
                <span className="font-semibold text-ink-black">{p.label}</span>
                {p.assumed ? <span className="text-smoke"> (partly by judgement)</span> : null}: {reasons[p.label]}
              </span>
            </button>
          </li>
        ) : null,
      )}
    </ul>
  ) : null;
  return (
    <div className={cn('grid gap-8', stacked ? 'grid-cols-1' : 'h-full', !stacked && (reasons ? 'grid-cols-[minmax(0,1fr)_330px]' : 'grid-cols-1'))}>
      <figure className={cn('flex min-w-0 flex-col gap-2', !stacked && 'h-full min-h-0')}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="xMidYMid meet"
          className={cn('w-full', !stacked && 'min-h-0 flex-1')}
          role="img"
          aria-label={`${slide.title}: ${xName} by ${yName}`}
        >
          <rect x={L} y={T} width={W - L - R} height={H - T - B} className="fill-ash-mist/60" rx="6" />
          {unit ? (
            <>
              <line x1={midX} y1={T} x2={midX} y2={H - B} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/20" />
              <line x1={L} y1={midY} x2={W - R} y2={midY} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/20" />
            </>
          ) : null}
          <line x1={L} y1={H - B} x2={W - R} y2={H - B} stroke="currentColor" className="text-ink-black/40" />
          <line x1={L} y1={T} x2={L} y2={H - B} stroke="currentColor" className="text-ink-black/40" />
          {/* Axis words sit on the axes: y along the left edge, x under the ends. */}
          <text transform={`translate(${L - 28} ${T + 4}) rotate(-90)`} textAnchor="end" className="fill-graphite text-[13px]">
            {twoLines(`${yHigh} ↑`).map((line, i) => (
              <tspan key={line} x="0" dy={i ? 15 : 0}>
                {line}
              </tspan>
            ))}
          </text>
          <text transform={`translate(${L - 28} ${H - B - 2}) rotate(-90)`} textAnchor="start" className="fill-graphite text-[13px]">
            {twoLines(yLow).map((line, i) => (
              <tspan key={line} x="0" dy={i ? 15 : 0}>
                {line}
              </tspan>
            ))}
          </text>
          <text x={L + 2} y={H - B + 24} textAnchor="start" className="fill-graphite text-[13px]">
            {xLow}
          </text>
          <text x={W - R} y={H - B + 24} textAnchor="end" className="fill-graphite text-[13px]">
            {xHigh} →
          </text>
          {dots.map((d, i) => {
            const mine = own(d.label);
            const on = hover === d.label || picked === d.label;
            const label = labels[i];
            const logo = slide.logos?.[d.label];
            return (
              <g
                key={d.label}
                onMouseEnter={() => setHover(d.label)}
                onMouseLeave={() => setHover(null)}
                onClick={() => toggle(d.label)}
                className={reasons ? 'cursor-pointer' : undefined}
                opacity={picked && picked !== d.label ? 0.45 : 1}
              >
                <circle cx={d.x} cy={d.y} r={22} fill="transparent" />
                {Math.hypot(d.x - d.tx, d.y - d.ty) > 4 ? (
                  <>
                    <line x1={d.tx} y1={d.ty} x2={d.x} y2={d.y} stroke="currentColor" className="text-ink-black/30" />
                    <circle cx={d.tx} cy={d.ty} r={2.5} className="fill-ink-black/50" />
                  </>
                ) : null}
                {!logo && Math.abs(label.y - 4 - d.y) > 6 ? (
                  <line x1={d.x} y1={d.y} x2={label.x} y2={label.y - 4} stroke="currentColor" className="text-ink-black/30" />
                ) : null}
                {logo ? (
                  <g>
                    <circle
                      cx={d.x}
                      cy={d.y}
                      r={mine ? 24 : on ? 23 : 20}
                      // Slightly darker than white, so pale logos still show.
                      style={{ fill: '#e9ebee', ...(mine ? {} : { color: on ? 'rgba(15,29,51,0.8)' : 'rgba(15,29,51,0.55)' }) }}
                      stroke={mine ? 'var(--brand-fill, #1d3f6e)' : 'currentColor'}
                      strokeWidth={mine || on ? 3 : 1.5}
                      strokeDasharray={d.raw.assumed && !mine ? '3 2' : undefined}
                    />
                    <image href={logo} x={d.x - (mine ? 20 : 13)} y={d.y - (mine ? 20 : 13)} width={mine ? 40 : 26} height={mine ? 40 : 26} preserveAspectRatio="xMidYMid meet" />
                  </g>
                ) : d.raw.assumed && !mine ? (
                  <circle cx={d.x} cy={d.y} r={on ? 8 : 7} className="fill-paper-white stroke-graphite" strokeWidth={2} strokeDasharray="3 2" />
                ) : (
                  <circle
                    cx={d.x}
                    cy={d.y}
                    r={mine ? 10 : on ? 8 : 7}
                    style={{ fill: mine ? 'var(--brand-fill, #1d3f6e)' : undefined }}
                    className={mine ? undefined : 'fill-graphite'}
                    stroke="white"
                    strokeWidth={2}
                  />
                )}
                <text
                  x={logo ? d.x : label.x}
                  y={logo ? d.y + (mine ? 40 : 35) : label.y}
                  textAnchor={logo ? 'middle' : label.anchor}
                  className={cn('fill-ink-black', logo ? 'text-[13px]' : 'text-[14px]', (mine || on) && 'font-semibold')}
                >
                  {d.label}
                </text>
              </g>
            );
          })}
        </svg>
        {slide.survey_note ? (
          <p className="shrink-0 text-[13px] text-graphite">{slide.survey_note}: positions come from prices and press, not from asking customers.</p>
        ) : null}
        {points.some((p) => p.assumed) ? (
          <span className="flex shrink-0 flex-wrap items-center gap-4 text-[13px] text-smoke">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-graphite" /> placed from the sources
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border-2 border-dashed border-graphite" /> partly by judgement: no source for one of the axes
            </span>
          </span>
        ) : null}
        {slide.takeaway ? (
          <p className="shrink-0 rounded-[14px] bg-[color-mix(in_srgb,var(--brand-fill,#1f1a17)_70%,black)] px-5 py-3 text-[15px] leading-[1.45] text-white">
            <span className="font-bold" style={{ color: 'var(--brand-2, #ffffff)' }}>What it tells us: </span>
            {slide.takeaway}
          </p>
        ) : null}
      </figure>
      {reasons ? (
        <aside className="flex min-h-0 flex-col gap-2.5">
          <span className="text-[13px] font-semibold tracking-[0.06em] text-smoke uppercase">Why each brand sits there</span>
          {stacked ? reasonList : <FitArea className="flex-1" min={0.6} watch={slide.number}>{reasonList}</FitArea>}
        </aside>
      ) : null}
    </div>
  );
}

function Matrix({ slide }: { slide: DeckSlide }) {
  return (
    <div className="grid grid-cols-2 gap-5">
      {(slide.cells ?? []).map((cell) => (
        <div key={cell.name} className="flex flex-col gap-2.5 rounded-[18px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-7 py-6">
          <h3 className="text-[22px] font-bold text-ink-black">{cell.name}</h3>
          <span className="text-[15px] text-smoke">{cell.detail}</span>
          <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[17px] leading-[1.45] text-graphite marker:text-[var(--brand-fill,#1d3f6e)]">
            {cell.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

/** Body for the framework slide kinds; null for anything else. */
export function FrameworkSlide({ slide, stacked = false }: { slide: DeckSlide; stacked?: boolean }) {
  if (slide.kind === 'forces') return <Forces slide={slide} />;
  if (slide.kind === 'scatter') return <Scatter slide={slide} stacked={stacked} />;
  if (slide.kind === 'matrix') return <Matrix slide={slide} />;
  return null;
}

const NAMES: Record<string, string> = {
  swot: 'SWOT',
  pestle: 'PESTLE',
  porter: 'Five forces',
  perceptual_map: 'Perceptual map',
  ansoff: 'Ansoff matrix',
  bcg: 'BCG matrix',
  brand_audit: 'Brand audit',
};

/**
 * Athena offers to draft the frameworks this project is missing, one job at a
 * time so they never compete for the database.
 */
export function DraftMissing({ missing, product }: { missing: string[]; product: string }) {
  const client = useQueryClient();
  const create = useCreateJob();
  const [queue, setQueue] = useState<string[]>([]);
  const [jobId, setJobId] = useState('');
  const job = useJob(jobId);
  const status = job.data?.status;

  useEffect(() => {
    // Start the next one only once the previous job has finished.
    const idle = !jobId || status === 'completed' || status === 'failed';
    if (!queue.length || create.isPending || !idle) return;
    const [next, ...rest] = queue;
    setQueue(rest);
    create.mutate(['deliverable', 'generate', next.replace(/_/g, '-'), '--product', product], {
      onSuccess: (res) => setJobId(res.id),
    });
    void client.invalidateQueries({ queryKey: keys.deck });
  }, [queue, status, jobId, create, product, client]);

  useEffect(() => {
    if (status === 'completed' || status === 'failed') void client.invalidateQueries({ queryKey: keys.deck });
  }, [status, client]);

  const busy = queue.length > 0 || status === 'running' || create.isPending;
  if (!missing.length && !busy) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-[16px] border border-ink-black/10 bg-paper-white px-4 py-3">
      <span className="text-[15px] text-graphite">
        {busy ? (
          <span className="inline-flex items-center gap-2">
            <Loader2 size={14} className="animate-spin" /> Athena is drafting the frameworks ({queue.length + 1} to go)…
          </span>
        ) : (
          <>Not drafted yet: {missing.map((k) => NAMES[k] ?? k).join(', ')}.</>
        )}
      </span>
      {!busy ? (
        <button
          type="button"
          onClick={() => setQueue(missing)}
          className="ml-auto rounded-[9px] bg-ink-black px-4 py-2 text-[13px] font-medium text-paper-white hover:opacity-90"
        >
          Draft them (uses AI credits)
        </button>
      ) : null}
    </div>
  );
}

/**
 * A map with only two or three brands says little. Offer to redraw it with
 * the five or six main competitors (a background job; costs AI credits).
 */
export function RedrawMap({ deck, product }: { deck: { slides: DeckSlide[] }; product: string }) {
  const client = useQueryClient();
  const create = useCreateJob();
  const [jobId, setJobId] = useState('');
  const status = useJob(jobId).data?.status;
  useEffect(() => {
    if (status === 'completed' || status === 'failed') void client.invalidateQueries({ queryKey: keys.deck });
  }, [status, client]);
  const map = deck.slides.find((s) => s.kind === 'scatter' && s.title === 'Where the brands sit');
  const count = map?.points?.length ?? 0;
  const busy = create.isPending || status === 'running';
  if (!map || (count >= 5 && !busy)) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-[16px] border border-ink-black/10 bg-paper-white px-4 py-3">
      <span className="text-[15px] text-graphite">
        {busy ? (
          <span className="inline-flex items-center gap-2">
            <Loader2 size={14} className="animate-spin" /> Athena is redrawing the positioning map with the main competitors…
          </span>
        ) : (
          <>The positioning map shows only {count} brands.</>
        )}
      </span>
      {!busy ? (
        <button
          type="button"
          onClick={() =>
            create.mutate(['deliverable', 'generate', 'perceptual-map', '--product', product], {
              onSuccess: (res) => setJobId(res.id),
            })
          }
          className="ml-auto rounded-[9px] bg-ink-black px-4 py-2 text-[13px] font-medium text-paper-white hover:opacity-90"
        >
          Redraw with 5–6 competitors (uses AI credits)
        </button>
      ) : null}
    </div>
  );
}
