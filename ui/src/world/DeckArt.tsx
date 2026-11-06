// Line art for the slides, cut like the room plates: fine engraved strokes in
// the company's colour. Everything draws in currentColor, so a slide sets the
// colour and the opacity and the art follows the brand.

import type { DeckSlide } from '../lib/api';

/** Concentric engraved rings with a hatched sun: the cover's big motif. */
export function CoverArt({ className }: { className?: string }) {
  const rings = Array.from({ length: 16 }, (_, i) => 40 + i * 22);
  const rays = Array.from({ length: 48 }, (_, i) => (i * Math.PI * 2) / 48);
  return (
    <svg viewBox="0 0 800 800" className={className} fill="none" stroke="currentColor" aria-hidden="true">
      {rings.map((r, i) => (
        <circle key={r} cx="400" cy="400" r={r} strokeWidth={i % 4 === 0 ? 1.4 : 0.6} strokeDasharray={i % 3 === 1 ? '2 5' : undefined} />
      ))}
      {rays.map((a) => (
        <line
          key={a}
          x1={400 + Math.cos(a) * 60}
          y1={400 + Math.sin(a) * 60}
          x2={400 + Math.cos(a) * 120}
          y2={400 + Math.sin(a) * 120}
          strokeWidth="0.7"
        />
      ))}
      {Array.from({ length: 9 }, (_, i) => (
        <line key={i} x1={360 + i * 10} y1={362 + Math.abs(4 - i) * 4} x2={360 + i * 10} y2={438 - Math.abs(4 - i) * 4} strokeWidth="0.8" />
      ))}
    </svg>
  );
}

/** Contour lines, like an engraved map: rising ground for growth. */
function Contours() {
  return (
    <>
      {Array.from({ length: 11 }, (_, i) => {
        const y = 150 - i * 11;
        return (
          <path
            key={i}
            d={`M0 ${y + 30} C 50 ${y + 10}, 80 ${y - 20 + i}, 130 ${y - 8} S 210 ${y - 40 + i * 2}, 260 ${y - 30}`}
            strokeWidth={i % 3 === 0 ? 1.2 : 0.6}
          />
        );
      })}
    </>
  );
}

/** Engraved waves: what could go wrong. */
function Waves() {
  return (
    <>
      {Array.from({ length: 12 }, (_, i) => {
        const y = 40 + i * 10;
        return (
          <path
            key={i}
            d={`M0 ${y} q 16 -10 32 0 t 32 0 t 32 0 t 32 0 t 32 0 t 32 0 t 32 0 t 32 0`}
            strokeWidth={i % 4 === 0 ? 1.2 : 0.6}
          />
        );
      })}
    </>
  );
}

/** A dotted path with way-markers: the order of moves. */
function Path() {
  return (
    <>
      <path d="M10 150 C 70 150, 70 90, 130 90 S 190 30, 250 30" strokeWidth="1.2" strokeDasharray="3 5" />
      {[
        [10, 150],
        [130, 90],
        [250, 30],
      ].map(([x, y]) => (
        <g key={x}>
          <circle cx={x} cy={y} r="9" strokeWidth="1.2" />
          <circle cx={x} cy={y} r="3" strokeWidth="0.8" />
        </g>
      ))}
      {Array.from({ length: 10 }, (_, i) => (
        <line key={i} x1={i * 26} y1="172" x2={i * 26 + 18} y2="172" strokeWidth="0.6" />
      ))}
    </>
  );
}

/** A laurel sprig: the default ornament. */
function Laurel() {
  const leaves = Array.from({ length: 9 }, (_, i) => i);
  return (
    <>
      <path d="M20 170 C 90 140, 160 90, 240 20" strokeWidth="1.1" />
      {leaves.map((i) => {
        const t = i / 9;
        const x = 20 + t * 220;
        const y = 170 - t * 150 - Math.sin(t * Math.PI) * 18;
        return (
          <g key={i} transform={`translate(${x} ${y}) rotate(${-40 + t * 10})`}>
            <path d="M0 0 C 8 -14, 26 -14, 34 0 C 26 8, 8 8, 0 0 Z" strokeWidth="0.8" />
            <path d="M2 0 L 32 0" strokeWidth="0.4" />
            <path d="M0 0 C -8 14, -26 14, -34 0 C -26 -8, -8 -8, 0 0 Z" strokeWidth="0.8" transform="rotate(70)" />
          </g>
        );
      })}
    </>
  );
}

const MOTIF: Partial<Record<DeckSlide['kind'], () => JSX.Element>> = {
  opportunities: Contours,
  headline: Contours,
  risks: Waves,
  forces: Waves,
  moves: Path,
};

/** A corner ornament for a content slide, chosen by what the slide says. */
export function SlideOrnament({ kind, className }: { kind: DeckSlide['kind']; className?: string }) {
  const Motif = MOTIF[kind] ?? Laurel;
  return (
    <svg viewBox="0 0 260 180" className={className} fill="none" stroke="currentColor" aria-hidden="true">
      <Motif />
    </svg>
  );
}
