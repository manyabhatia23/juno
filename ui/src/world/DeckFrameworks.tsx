// Slides for the frameworks beyond SWOT and PESTLE (five forces, brand maps,
// Ansoff, BCG), and Athena's offer to draft the ones a project is missing.

import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { cn } from '../lib/cn';
import type { DeckSlide } from '../lib/api';
import { keys, useCreateJob, useJob } from '../lib/queries';

const INTENSITY: Record<string, { label: string; level: number }> = {
  low: { label: 'Low', level: 1 },
  medium: { label: 'Medium', level: 2 },
  high: { label: 'High', level: 3 },
  unclear: { label: 'Unclear', level: 0 },
};

function Forces({ slide }: { slide: DeckSlide }) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {(slide.forces ?? []).map((force) => {
        const intensity = INTENSITY[force.intensity] ?? INTENSITY.unclear;
        return (
          <div key={force.name} className="flex flex-col gap-2 rounded-[12px] border border-ink-black/10 bg-paper-white p-5">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-[17px] font-semibold text-ink-black">{force.name}</h3>
              <span className="flex items-center gap-1" title={`Intensity: ${intensity.label}`}>
                {[1, 2, 3].map((n) => (
                  <span
                    key={n}
                    className={cn(
                      'h-2.5 w-5 rounded-[2px]',
                      n <= intensity.level ? 'bg-signal-blue' : 'bg-ink-black/10',
                    )}
                  />
                ))}
                <span className="ml-1.5 text-[13px] text-smoke">{intensity.label}</span>
              </span>
            </div>
            {force.items.length ? (
              force.items.map((item) => (
                <p key={item} className="text-[15px] leading-[1.4] text-graphite">
                  {item}
                </p>
              ))
            ) : (
              <p className="text-[15px] italic text-smoke">Nothing found in the sources.</p>
            )}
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
function Scatter({ slide }: { slide: DeckSlide }) {
  const points = slide.points ?? [];
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const unit = xs.every((x) => x >= 0 && x <= 1) && ys.every((y) => y >= 0 && y <= 1);
  const [x0, x1] = unit ? [0, 1] : [Math.min(0, ...xs), Math.max(...xs) * 1.15 || 1];
  const [y0, y1] = unit ? [0, 1] : [Math.min(0, ...ys), Math.max(...ys) * 1.15 || 1];
  const W = 760;
  const H = 360;
  const pad = 30;
  // Marks sit inside an inner margin so logos and labels never cross the frame.
  const inner = 48;
  const sx = (x: number) => pad + inner + ((x - x0) / (x1 - x0 || 1)) * (W - (pad + inner) * 2);
  const sy = (y: number) => H - pad - inner - ((y - y0) / (y1 - y0 || 1)) * (H - (pad + inner) * 2);
  const [hover, setHover] = useState<string | null>(null);
  const [xLow, xHigh, xName] = axisEnds(slide.x_axis);
  const [yLow, yHigh, yName] = axisEnds(slide.y_axis);
  const own = (label: string) =>
    !!slide.highlight && label.toLowerCase().replace(/[^a-z0-9]/g, '') === slide.highlight.toLowerCase().replace(/[^a-z0-9]/g, '');
  const dots = spread(
    points.map((p) => ({ ...p, x: sx(p.x), y: sy(p.y), tx: sx(p.x), ty: sy(p.y), raw: p })),
    slide.logos && Object.keys(slide.logos).length ? 86 : 26,
    { x0: pad + 20, x1: W - pad - 20, y0: pad + 20, y1: H - pad - 30 },
  );
  const labels = placeLabels(dots, W);
  return (
    <div className={cn('grid h-full gap-6', slide.reasons && Object.keys(slide.reasons).length ? 'grid-cols-[minmax(0,1fr)_320px]' : 'grid-cols-1')}>
    <figure className="flex h-full min-h-0 flex-col gap-1">
      <span className="text-[12px] text-smoke">↑ {yHigh}</span>
      <div className="flex min-h-0 flex-1 gap-2">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          preserveAspectRatio="xMidYMid meet"
          className="h-full min-h-[240px] w-full"
          role="img"
          aria-label={`${slide.title}: ${xName} by ${yName}`}
        >
          <rect x={pad} y={pad} width={W - pad * 2} height={H - pad * 2} className="fill-ash-mist/60" rx="6" />
          {unit ? (
            <>
              <line x1={W / 2} y1={pad} x2={W / 2} y2={H - pad} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/20" />
              <line x1={pad} y1={H / 2} x2={W - pad} y2={H / 2} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/20" />
            </>
          ) : null}
          <line x1={pad} y1={H - pad} x2={W - pad} y2={H - pad} stroke="currentColor" className="text-ink-black/40" />
          <line x1={pad} y1={pad} x2={pad} y2={H - pad} stroke="currentColor" className="text-ink-black/40" />
          {dots.map((d, i) => {
            const mine = own(d.label);
            const on = hover === d.label;
            const label = labels[i];
            return (
              <g key={d.label} onMouseEnter={() => setHover(d.label)} onMouseLeave={() => setHover(null)}>
                <circle cx={d.x} cy={d.y} r={18} fill="transparent" />
                {Math.hypot(d.x - d.tx, d.y - d.ty) > 4 ? (
                  <>
                    <line x1={d.tx} y1={d.ty} x2={d.x} y2={d.y} stroke="currentColor" className="text-ink-black/30" />
                    <circle cx={d.tx} cy={d.ty} r={2.5} className="fill-ink-black/50" />
                  </>
                ) : null}
                {!slide.logos?.[d.label] && Math.abs(label.y - 4 - d.y) > 6 ? (
                  <line x1={d.x} y1={d.y} x2={label.x} y2={label.y - 4} stroke="currentColor" className="text-ink-black/30" />
                ) : null}
                {slide.logos?.[d.label] ? (
                  <g>
                    <circle
                      cx={d.x}
                      cy={d.y}
                      r={mine ? 24 : 20}
                      className="fill-paper-white"
                      stroke={mine ? 'var(--brand-fill, #1d3f6e)' : 'currentColor'}
                      strokeWidth={mine ? 3 : 1.5}
                      strokeDasharray={d.raw.assumed && !mine ? '3 2' : undefined}
                      style={mine ? undefined : { color: 'rgba(15,29,51,0.35)' }}
                    />
                    <image
                      href={slide.logos[d.label]}
                      x={d.x - (mine ? 16 : 13)}
                      y={d.y - (mine ? 16 : 13)}
                      width={mine ? 32 : 26}
                      height={mine ? 32 : 26}
                      preserveAspectRatio="xMidYMid meet"
                    />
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
                  x={slide.logos?.[d.label] ? d.x : label.x}
                  y={slide.logos?.[d.label] ? d.y + (mine ? 40 : 35) : label.y}
                  textAnchor={slide.logos?.[d.label] ? 'middle' : label.anchor}
                  className={cn('fill-ink-black', slide.logos?.[d.label] ? 'text-[12px]' : 'text-[14px]', mine && 'font-semibold')}
                >
                  {d.label}
                  {on ? ` (${d.raw.x}, ${d.raw.y})` : ''}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption className="flex flex-col gap-1.5 text-[12px] text-smoke">
        <span className="flex justify-between gap-4">
          <span>↓ {yLow} · ← {xLow}</span>
          <span>{xHigh} →</span>
        </span>
        {points.some((p) => p.assumed) ? (
          <span className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-graphite" /> placed from the sources
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border-2 border-dashed border-graphite" /> placed by category knowledge, not evidence
            </span>
          </span>
        ) : null}
      </figcaption>
      {slide.takeaway ? (
        <p className="mt-1 rounded-[12px] bg-[#1f1a17] px-4 py-2.5 text-[14px] leading-[1.4] text-white">
          <span className="font-bold" style={{ color: 'var(--brand-2, #e9c46a)' }}>What it tells us: </span>
          {slide.takeaway}
        </p>
      ) : null}
    </figure>
    {slide.reasons && Object.keys(slide.reasons).length ? (
      <aside className="flex min-h-0 flex-col gap-2 overflow-hidden">
        <span className="text-[12px] font-semibold tracking-[0.06em] text-smoke uppercase">Why each brand sits there</span>
        <ul className="flex flex-col gap-2">
          {points.map((p) =>
            slide.reasons?.[p.label] ? (
              <li key={p.label} className="flex gap-2.5">
                {slide.logos?.[p.label] ? (
                  <img src={slide.logos[p.label]} alt="" className="mt-0.5 h-6 w-6 shrink-0 object-contain" />
                ) : (
                  <span className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-graphite" />
                )}
                <span className="min-w-0 text-[12.5px] leading-[1.35] text-graphite">
                  <span className="font-semibold text-ink-black">{p.label}</span>
                  {p.assumed ? <span className="text-smoke"> (placed by judgement)</span> : null}: {slide.reasons[p.label]}
                </span>
              </li>
            ) : null,
          )}
        </ul>
      </aside>
    ) : null}
    </div>
  );
}

function Matrix({ slide }: { slide: DeckSlide }) {
  return (
    <div className="grid grid-cols-1 gap-[2px] overflow-hidden rounded-[12px] bg-ink-black/10 md:grid-cols-2">
      {(slide.cells ?? []).map((cell) => (
        <div key={cell.name} className="flex flex-col gap-2 bg-paper-white p-5">
          <h3 className="text-[17px] font-semibold text-ink-black">{cell.name}</h3>
          <span className="text-[13px] text-smoke">{cell.detail}</span>
          {cell.items.map((item) => (
            <p key={item} className="line-clamp-2 text-[15px] leading-[1.4] text-graphite">
              {item}
            </p>
          ))}
        </div>
      ))}
    </div>
  );
}

/** Body for the framework slide kinds; null for anything else. */
export function FrameworkSlide({ slide }: { slide: DeckSlide }) {
  if (slide.kind === 'forces') return <Forces slide={slide} />;
  if (slide.kind === 'scatter') return <Scatter slide={slide} />;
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
