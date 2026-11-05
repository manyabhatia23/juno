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

/** A labelled scatter: brand map (0–1 axes) or BCG (share × growth). */
function Scatter({ slide }: { slide: DeckSlide }) {
  const points = slide.points ?? [];
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const unit = xs.every((x) => x >= 0 && x <= 1) && ys.every((y) => y >= 0 && y <= 1);
  const [x0, x1] = unit ? [0, 1] : [Math.min(0, ...xs), Math.max(...xs) * 1.15 || 1];
  const [y0, y1] = unit ? [0, 1] : [Math.min(0, ...ys), Math.max(...ys) * 1.15 || 1];
  const W = 720;
  const H = 360;
  const pad = 36;
  const sx = (x: number) => pad + ((x - x0) / (x1 - x0 || 1)) * (W - pad * 2);
  const sy = (y: number) => H - pad - ((y - y0) / (y1 - y0 || 1)) * (H - pad * 2);
  const [hover, setHover] = useState<string | null>(null);
  return (
    <figure className="flex flex-col gap-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${slide.title}: ${slide.x_axis} by ${slide.y_axis}`}>
        <line x1={pad} y1={H - pad} x2={W - pad} y2={H - pad} stroke="currentColor" className="text-ink-black/30" />
        <line x1={pad} y1={pad} x2={pad} y2={H - pad} stroke="currentColor" className="text-ink-black/30" />
        {unit ? (
          <>
            <line x1={W / 2} y1={pad} x2={W / 2} y2={H - pad} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/15" />
            <line x1={pad} y1={H / 2} x2={W - pad} y2={H / 2} stroke="currentColor" strokeDasharray="4 4" className="text-ink-black/15" />
          </>
        ) : null}
        {points.map((p) => (
          <g
            key={p.label}
            onMouseEnter={() => setHover(p.label)}
            onMouseLeave={() => setHover(null)}
            className="cursor-default"
          >
            <circle cx={sx(p.x)} cy={sy(p.y)} r={hover === p.label ? 9 : 7} className="fill-signal-blue" stroke="white" strokeWidth={2} />
            <text x={sx(p.x) + 11} y={sy(p.y) + 4} className="fill-ink-black text-[13px]">
              {p.label}
              {hover === p.label ? ` (${p.x}, ${p.y})` : ''}
            </text>
          </g>
        ))}
      </svg>
      <figcaption className="flex justify-between text-[13px] text-smoke">
        <span>↑ {slide.y_axis}</span>
        <span>{slide.x_axis} →</span>
      </figcaption>
    </figure>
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
