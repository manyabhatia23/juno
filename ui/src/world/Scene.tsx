// Room backdrops drawn as engraved plates: ink lines on toned paper, shade
// built from parallel and cross hatching, the way an old book illustration is
// cut. Each scene is a 1200x420 picture cropped to fill its box.

import { useId, type ReactNode } from 'react';
import type { SceneKind } from './rooms';

// Small seeded random so books, stars and stones land in the same place on
// every render.
function seeded(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Hatch fills shared by every plate. Names: h = horizontal, d = diagonal,
// b = back-diagonal, x = cross, v = vertical, s = stipple; l/m/d = density.
type Fill = 'hl' | 'hm' | 'hd' | 'dl' | 'dm' | 'dd' | 'bm' | 'xm' | 'xd' | 'vm' | 'vd' | 'sl';

interface Plate {
  /** `url(#...)` for a hatch fill, unique to this scene instance. */
  f: (fill: Fill) => string;
  ink: string;
  paper: string;
}

function Hatches({ id, ink }: { id: (fill: Fill) => string; ink: string }) {
  const line = (fill: Fill, gap: number, width: number, angle: number) => (
    <pattern
      key={fill}
      id={id(fill)}
      width={gap}
      height={gap}
      patternUnits="userSpaceOnUse"
      patternTransform={`rotate(${angle})`}
    >
      <line x1="0" y1={gap / 2} x2={gap} y2={gap / 2} stroke={ink} strokeWidth={width} />
    </pattern>
  );
  const cross = (fill: Fill, gap: number, width: number) => (
    <pattern
      key={fill}
      id={id(fill)}
      width={gap}
      height={gap}
      patternUnits="userSpaceOnUse"
      patternTransform="rotate(45)"
    >
      <line x1="0" y1={gap / 2} x2={gap} y2={gap / 2} stroke={ink} strokeWidth={width} />
      <line x1={gap / 2} y1="0" x2={gap / 2} y2={gap} stroke={ink} strokeWidth={width} />
    </pattern>
  );
  return (
    <>
      {line('hl', 6, 0.55, 0)}
      {line('hm', 3.6, 0.6, 0)}
      {line('hd', 2.4, 0.85, 0)}
      {line('dl', 5, 0.55, -45)}
      {line('dm', 3.2, 0.65, -45)}
      {line('dd', 2.2, 0.85, -45)}
      {line('bm', 3.2, 0.6, 45)}
      {line('vm', 3.4, 0.7, 90)}
      {line('vd', 2.2, 0.9, 90)}
      {cross('xm', 4, 0.6)}
      {cross('xd', 2.6, 0.8)}
      <pattern key="sl" id={id('sl')} width="7" height="7" patternUnits="userSpaceOnUse">
        <circle cx="1.5" cy="1.5" r="0.7" fill={ink} />
        <circle cx="5" cy="4.8" r="0.55" fill={ink} />
      </pattern>
    </>
  );
}

// ------------------------------------------------------------------ motifs

/** A cumulus cut as a scalloped outline with ruled shading on its belly. */
function Cloud({ p, cx, cy, w, h, bumps = 7 }: { p: Plate; cx: number; cy: number; w: number; h: number; bumps?: number }) {
  const x0 = cx - w / 2;
  const top = (x: number) => cy - (h / 2) * Math.sqrt(Math.max(0, 1 - ((x - cx) / (w / 2)) ** 2));
  const r = (w / bumps) * 0.62;
  let d = `M${x0} ${cy}`;
  for (let i = 1; i <= bumps; i += 1) {
    const x = x0 + (i * w) / bumps;
    d += ` A${r} ${r} 0 0 1 ${x.toFixed(1)} ${top(x).toFixed(1)}`;
  }
  d += ` Q${cx} ${cy + h * 0.22} ${x0} ${cy}Z`;
  const shade: ReactNode[] = [];
  for (let y = cy - h * 0.12; y < cy + h * 0.16; y += 3.2) {
    const k = (y - cy) / (h * 0.55);
    const half = (w / 2) * Math.sqrt(Math.max(0, 1 - k * k)) * 0.86;
    shade.push(<line key={y} x1={cx - half} y1={y} x2={cx + half * 0.9} y2={y} />);
  }
  return (
    <g>
      <path d={d} fill={p.paper} stroke={p.ink} strokeWidth="1.1" strokeLinejoin="round" />
      <g stroke={p.ink} strokeWidth="0.55" opacity="0.85">
        {shade}
      </g>
    </g>
  );
}

/** One fluted column with a hatched shadow side, capital and base. */
function Column({ p, x, top, w, h }: { p: Plate; x: number; top: number; w: number; h: number }) {
  return (
    <g stroke={p.ink}>
      <rect x={x} y={top} width={w} height={h} fill={p.paper} strokeWidth="0.9" />
      <rect x={x + w * 0.62} y={top} width={w * 0.38} height={h} fill={p.f('vm')} stroke="none" />
      {[0.25, 0.45, 0.62].map((t) => (
        <line key={t} x1={x + w * t} y1={top + 3} x2={x + w * t} y2={top + h - 3} strokeWidth="0.5" />
      ))}
      <rect x={x - w * 0.2} y={top - 6} width={w * 1.4} height="6" fill={p.paper} strokeWidth="0.9" />
      <rect x={x - w * 0.15} y={top + h} width={w * 1.3} height="5" fill={p.paper} strokeWidth="0.9" />
    </g>
  );
}

/** A temple front: steps, columns before a dark cella, entablature, pediment. */
function Temple({ p, x, base, width, columns }: { p: Plate; x: number; base: number; width: number; columns: number }) {
  const colW = width / (columns * 2 - 1);
  const colH = width * 0.42;
  const top = base - colH;
  const peak = top - 22 - width * 0.17;
  return (
    <g>
      <rect x={x} y={top} width={width} height={colH} fill={p.f('xd')} />
      {Array.from({ length: columns }, (_, i) => (
        <Column key={i} p={p} x={x + i * colW * 2} top={top} w={colW} h={colH} />
      ))}
      <g stroke={p.ink} strokeWidth="0.9">
        <rect x={x - 14} y={top - 22} width={width + 28} height="16" fill={p.paper} />
        <rect x={x - 14} y={top - 22} width={width + 28} height="16" fill={p.f('hl')} />
        <line x1={x - 14} y1={top - 12} x2={x + width + 14} y2={top - 12} />
        <polygon points={`${x - 22},${top - 22} ${x + width / 2},${peak} ${x + width + 22},${top - 22}`} fill={p.paper} />
        <polygon
          points={`${x + 6},${top - 26} ${x + width / 2},${peak + 9} ${x + width - 6},${top - 26}`}
          fill={p.f('dm')}
        />
        {[0, 1, 2].map((i) => (
          <rect
            key={i}
            x={x - 20 - i * 10}
            y={base + 5 + i * 7}
            width={width + 40 + i * 20}
            height="7"
            fill={p.paper}
          />
        ))}
        <rect x={x - 40} y={base + 12} width={width + 80} height="14" fill={p.f('hl')} stroke="none" />
      </g>
    </g>
  );
}

/** A cypress: a tall flame of dense hatching with a nicked outline. */
function Cypress({ p, x, base, h }: { p: Plate; x: number; base: number; h: number }) {
  const w = h * 0.12;
  const d = `M${x} ${base - h} C${x + w * 1.2} ${base - h * 0.7} ${x + w * 1.1} ${base - h * 0.2} ${x + w * 0.4} ${base} L${x - w * 0.4} ${base} C${x - w * 1.1} ${base - h * 0.2} ${x - w * 1.2} ${base - h * 0.7} ${x} ${base - h}Z`;
  return (
    <g>
      <path d={d} fill={p.paper} />
      <path d={d} fill={p.f('xd')} stroke={p.ink} strokeWidth="1" />
      <path d={d} fill={p.f('dd')} opacity="0.6" />
    </g>
  );
}

/** A small robed figure, outlined, with drapery folds and a cast shadow. */
function Figure({ p, x, y, s = 1, flip = false }: { p: Plate; x: number; y: number; s?: number; flip?: boolean }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -s : s} ${s})`} stroke={p.ink} strokeWidth="0.9">
      <ellipse cx="2" cy="1" rx="13" ry="3" fill={p.f('hm')} stroke="none" />
      <path d="M-9 0 L-6 -27 Q0 -32 6 -27 L10 0Z" fill={p.paper} />
      <path d="M1 -28 L10 0 L3 0Z" fill={p.f('dm')} stroke="none" />
      <path d="M-3 -24 L-5 0 M2 -25 L1 0 M-6 -14 Q0 -10 7 -16" fill="none" strokeWidth="0.5" />
      <circle cx="0" cy="-34" r="5.2" fill={p.paper} />
      <path d="M0 -39 A5.2 5.2 0 0 1 0 -28.8Z" fill={p.f('dm')} stroke="none" />
    </g>
  );
}

/** Ruled sky: denser lines toward the top, the way a plate darkens its sky. */
function RuledSky({ p, to }: { p: Plate; to: number }) {
  return (
    <g>
      <rect width="1200" height={to} fill={p.f('hl')} />
      <rect width="1200" height={to * 0.38} fill={p.f('hm')} opacity="0.75" />
    </g>
  );
}

/** Engraved sun: a clear disc with ruled rays. */
function Sun({ p, cx, cy, r }: { p: Plate; cx: number; cy: number; r: number }) {
  const rays = Array.from({ length: 28 }, (_, i) => {
    const a = (i / 28) * Math.PI * 2;
    const long = i % 2 === 0 ? 2.1 : 1.6;
    return (
      <line
        key={i}
        x1={cx + Math.cos(a) * r * 1.2}
        y1={cy + Math.sin(a) * r * 1.2}
        x2={cx + Math.cos(a) * r * long}
        y2={cy + Math.sin(a) * r * long}
      />
    );
  });
  return (
    <g stroke={p.ink}>
      <circle cx={cx} cy={cy} r={r * 2.2} fill={p.paper} stroke="none" />
      <g strokeWidth="0.6">{rays}</g>
      <circle cx={cx} cy={cy} r={r} fill={p.paper} strokeWidth="1" />
    </g>
  );
}

// ------------------------------------------------------------------ plates

function AtriumScene({ p }: { p: Plate }) {
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      {/* An open sky behind the words on the left, ruled more densely to the right. */}
      <rect width="1200" height="300" fill={p.f('hl')} opacity="0.45" />
      <rect x="660" width="540" height="150" fill={p.f('hm')} opacity="0.6" />
      <Sun p={p} cx={840} cy={190} r={34} />
      <Cloud p={p} cx={760} cy={70} w={250} h={62} />
      <Cloud p={p} cx={1060} cy={120} w={300} h={84} bumps={8} />
      <Cloud p={p} cx={110} cy={150} w={260} h={70} bumps={7} />
      {/* Far hills under a stipple, the aqueduct striding across them. */}
      <path d="M0 292 Q 200 248 420 278 T 820 262 T 1200 284 V420 H0Z" fill={p.paper} stroke={p.ink} strokeWidth="0.9" />
      <path d="M0 292 Q 200 248 420 278 T 820 262 T 1200 284 V420 H0Z" fill={p.f('sl')} />
      <g stroke={p.ink} strokeWidth="0.8">
        <rect x="-40" y="236" width="340" height="10" fill={p.paper} />
        <rect x="-40" y="236" width="340" height="10" fill={p.f('hm')} />
        {Array.from({ length: 8 }, (_, i) => (
          <g key={i}>
            <path d={`M${-32 + i * 42} 246 h34 v46 h-34z`} fill={p.paper} />
            <path d={`M${-26 + i * 42} 292 v-30 a11 13 0 0 1 22 0 v30z`} fill={p.f('xd')} />
          </g>
        ))}
      </g>
      <Temple p={p} x={640} base={300} width={300} columns={6} />
      <Cypress p={p} x={598} base={332} h={180} />
      <Cypress p={p} x={990} base={336} h={196} />
      <Cypress p={p} x={1036} base={340} h={150} />
      <Cypress p={p} x={140} base={345} h={136} />
      <Cypress p={p} x={172} base={345} h={104} />
      {/* Terrace, reflecting pool and the dark hedge in the foreground. */}
      <g stroke={p.ink} strokeWidth="0.9">
        <rect x="0" y="330" width="1200" height="16" fill={p.paper} />
        <rect x="0" y="346" width="1200" height="74" fill={p.paper} />
        <rect x="0" y="346" width="1200" height="74" fill={p.f('xm')} stroke="none" />
        <rect x="0" y="370" width="1200" height="50" fill={p.f('xd')} stroke="none" />
        <ellipse cx="790" cy="378" rx="300" ry="20" fill={p.paper} />
        <ellipse cx="790" cy="378" rx="300" ry="20" fill={p.f('hl')} />
      </g>
    </>
  );
}

function LibraryScene({ p }: { p: Plate }) {
  const rand = seeded(7);
  const bays = [70, 340, 610, 880];
  const books: ReactNode[] = [];
  const spine: Fill[] = ['vm', 'vd', 'xm', 'dm', 'hm'];
  bays.forEach((bx) => {
    for (let shelf = 0; shelf < 5; shelf += 1) {
      let cx = bx + 26;
      const sy = 150 + shelf * 46;
      while (cx < bx + 220) {
        const w = 6 + rand() * 7;
        const h = 28 + rand() * 12;
        const fill = rand() < 0.3 ? p.paper : p.f(spine[Math.floor(rand() * spine.length)]);
        books.push(
          <rect key={`${bx}-${shelf}-${cx}`} x={cx} y={sy + 40 - h} width={w} height={h} fill={fill} />,
        );
        if (rand() < 0.35) {
          books.push(
            <line key={`b${bx}-${shelf}-${cx}`} x1={cx} y1={sy + 40 - h + 6} x2={cx + w} y2={sy + 40 - h + 6} />,
          );
        }
        cx += w + 0.8;
      }
    }
  });
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      <rect width="1200" height="420" fill={p.f('xd')} />
      <rect width="1200" height="420" fill={p.f('dd')} opacity="0.7" />
      {/* Lettered frieze. */}
      <g stroke={p.ink} strokeWidth="1">
        <rect x="-2" y="36" width="1204" height="44" fill={p.paper} />
        <line x1="0" y1="42" x2="1200" y2="42" />
        <line x1="0" y1="74" x2="1200" y2="74" />
      </g>
      <text
        x="600"
        y="66"
        textAnchor="middle"
        fontFamily="Cinzel, serif"
        fontSize="20"
        letterSpacing="9"
        fill={p.ink}
      >
        SAPIENTIA · VERITAS · FONTES · MEMORIA
      </text>
      {bays.map((bx) => (
        <g key={bx} stroke={p.ink}>
          <path d={`M${bx - 10} 400 V150 a135 78 0 0 1 270 0 V400`} fill={p.paper} strokeWidth="1.2" />
          <path d={`M${bx - 10} 400 V150 a135 78 0 0 1 270 0 V400`} fill={p.f('hm')} strokeWidth="0" />
          <path d={`M${bx} 400 V150 a125 70 0 0 1 250 0 V400Z`} fill={p.paper} strokeWidth="1" />
          <path d={`M${bx} 400 V150 a125 70 0 0 1 250 0 V400Z`} fill={p.f('xm')} strokeWidth="0" />
          {Array.from({ length: 5 }, (_, s) => (
            <rect key={s} x={bx + 20} y={190 + s * 46} width="210" height="5" fill={p.paper} strokeWidth="0.8" />
          ))}
        </g>
      ))}
      <g stroke={p.ink} strokeWidth="0.6">
        {books}
      </g>
      {/* Gallery rail with balusters, and the boarded floor. */}
      <g stroke={p.ink} strokeWidth="0.9">
        <rect x="0" y="118" width="1200" height="8" fill={p.paper} />
        {Array.from({ length: 60 }, (_, i) => (
          <line key={i} x1={i * 20 + 5} y1="108" x2={i * 20 + 5} y2="118" />
        ))}
        <line x1="0" y1="108" x2="1200" y2="108" />
        <rect x="0" y="392" width="1200" height="28" fill={p.paper} />
        <rect x="0" y="392" width="1200" height="28" fill={p.f('hm')} />
      </g>
    </>
  );
}

function AgoraScene({ p }: { p: Plate }) {
  const people = [
    { x: 330, s: 1, f: false },
    { x: 362, s: 0.94, f: true },
    { x: 520, s: 1.05, f: false },
    { x: 548, s: 0.9, f: true },
    { x: 720, s: 1, f: false },
    { x: 758, s: 1.02, f: true },
    { x: 900, s: 0.95, f: false },
  ];
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      <RuledSky p={p} to={170} />
      <Cloud p={p} cx={260} cy={70} w={300} h={76} bumps={8} />
      <Cloud p={p} cx={760} cy={55} w={240} h={56} />
      <Cloud p={p} cx={1080} cy={95} w={260} h={70} />
      {/* The stoa: a long colonnade before a shadowed walk. */}
      <rect x="60" y="188" width="1080" height="96" fill={p.f('xd')} />
      {Array.from({ length: 24 }, (_, i) => (
        <Column key={i} p={p} x={78 + i * 45} top={188} w={16} h={96} />
      ))}
      <g stroke={p.ink} strokeWidth="0.9">
        <rect x="56" y="160" width="1088" height="22" fill={p.paper} />
        <rect x="56" y="160" width="1088" height="9" fill={p.f('hm')} />
        <line x1="56" y1="174" x2="1144" y2="174" />
        {Array.from({ length: 54 }, (_, i) => (
          <line key={i} x1={66 + i * 20} y1="174" x2={66 + i * 20} y2="182" strokeWidth="0.6" />
        ))}
        <rect x="40" y="288" width="1120" height="10" fill={p.paper} />
      </g>
      {/* Paved square in perspective, lightly stippled. */}
      <g stroke={p.ink}>
        <path d="M0 298 H1200 V420 H0Z" fill={p.f('sl')} stroke="none" />
        {Array.from({ length: 15 }, (_, i) => (
          <line key={i} x1={600} y1={298} x2={-800 + i * 200} y2={420} strokeWidth="0.7" />
        ))}
        {[310, 326, 348, 378, 414].map((y) => (
          <line key={y} x1="0" y1={y} x2="1200" y2={y} strokeWidth="0.7" />
        ))}
        <rect x="0" y="392" width="1200" height="28" fill={p.f('dm')} stroke="none" />
      </g>
      {people.map((person) => (
        <Figure key={person.x} p={p} x={person.x} y={300} s={person.s} flip={person.f} />
      ))}
    </>
  );
}

function ScriptoriumScene({ p }: { p: Plate }) {
  const arch = 'M470 330 V140 a130 120 0 0 1 260 0 V330Z';
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      <rect width="1200" height="420" fill={p.f('xd')} />
      <rect width="1200" height="420" fill={p.f('hd')} opacity="0.6" />
      {/* Stone reveal around the window, then the bright glazing. */}
      <path d="M448 340 V138 a152 140 0 0 1 304 0 V340Z" fill={p.paper} stroke={p.ink} strokeWidth="1.2" />
      <path d="M448 340 V138 a152 140 0 0 1 304 0 V340Z" fill={p.f('dm')} />
      <path d={arch} fill={p.paper} stroke={p.ink} strokeWidth="1.4" />
      <g stroke={p.ink} strokeWidth="0.4" opacity="0.7">
        {Array.from({ length: 14 }, (_, i) => (
          <line key={`a${i}`} x1={470 + i * 20} y1="40" x2={470 + i * 20 - 120} y2="330" />
        ))}
        {Array.from({ length: 14 }, (_, i) => (
          <line key={`b${i}`} x1={470 + i * 20 - 120} y1="40" x2={470 + i * 20} y2="330" />
        ))}
      </g>
      <g stroke={p.ink} strokeWidth="6">
        <line x1="600" y1="22" x2="600" y2="330" />
        <line x1="470" y1="200" x2="730" y2="200" />
        <line x1="470" y1="265" x2="730" y2="265" />
      </g>
      {/* Shafts of light falling to the desk. */}
      <g stroke={p.paper} strokeWidth="1.2" opacity="0.55">
        {Array.from({ length: 9 }, (_, i) => (
          <line key={i} x1={480 + i * 30} y1="330" x2={300 + i * 75} y2="420" />
        ))}
      </g>
      {/* Desk, open book, quill and candle. */}
      <g stroke={p.ink} strokeWidth="1">
        <rect x="180" y="330" width="840" height="16" fill={p.paper} />
        <rect x="180" y="346" width="840" height="74" fill={p.paper} />
        <rect x="180" y="346" width="840" height="74" fill={p.f('vd')} />
        <path d="M470 330 Q530 300 600 322 Q670 300 730 330Z" fill={p.paper} />
        <line x1="600" y1="322" x2="600" y2="330" />
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i} strokeWidth="0.5">
            <line x1={500} y1={314 + i * 3} x2={585} y2={318 + i * 3} />
            <line x1={615} y1={318 + i * 3} x2={700} y2={314 + i * 3} />
          </g>
        ))}
        <path d="M760 330 Q800 240 872 198 Q815 262 772 330Z" fill={p.paper} />
        <path d="M772 330 Q805 262 872 198" fill="none" strokeWidth="0.8" />
        {Array.from({ length: 12 }, (_, i) => {
          const t = i / 12;
          const x = 778 + t * 84;
          const y = 318 - t * 112;
          return <line key={i} x1={x} y1={y} x2={x - 10} y2={y - 6} strokeWidth="0.5" />;
        })}
      </g>
      <circle cx="320" cy="262" r="70" fill={p.paper} />
      <circle cx="320" cy="262" r="70" fill={p.f('hl')} />
      <g stroke={p.ink} strokeWidth="1">
        <rect x="311" y="282" width="18" height="48" fill={p.paper} />
        <rect x="321" y="282" width="8" height="48" fill={p.f('vm')} stroke="none" />
        <path d="M320 258 Q311 271 320 282 Q329 271 320 258Z" fill={p.paper} />
        <line x1="320" y1="276" x2="320" y2="282" />
        <rect x="294" y="326" width="52" height="6" fill={p.paper} />
      </g>
    </>
  );
}

function ObservatoryScene({ p }: { p: Plate }) {
  const rand = seeded(42);
  const stars = Array.from({ length: 90 }, (_, i) => ({
    x: rand() * 1200,
    y: rand() * 280,
    r: rand(),
    d: (rand() * 4).toFixed(2),
    i,
  }));
  const constellation: [number, number][] = [
    [180, 90],
    [250, 60],
    [320, 95],
    [300, 150],
    [380, 170],
  ];
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      <rect width="1200" height="300" fill={p.f('hl')} opacity="0.35" />
      {stars.map((s) =>
        s.r > 0.8 ? (
          <g
            key={s.i}
            stroke={p.ink}
            strokeWidth="0.9"
            style={{ animation: `twinkle 3.5s ${s.d}s ease-in-out infinite` }}
          >
            <line x1={s.x - 4} y1={s.y} x2={s.x + 4} y2={s.y} />
            <line x1={s.x} y1={s.y - 4} x2={s.x} y2={s.y + 4} />
          </g>
        ) : (
          <circle
            key={s.i}
            cx={s.x}
            cy={s.y}
            r={0.6 + s.r * 0.9}
            fill={p.ink}
            style={{ animation: `twinkle 3.5s ${s.d}s ease-in-out infinite` }}
          />
        ),
      )}
      <polyline
        points={constellation.map(([x, y]) => `${x},${y}`).join(' ')}
        fill="none"
        stroke={p.ink}
        strokeWidth="0.8"
        strokeDasharray="3 4"
      />
      {constellation.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="3" fill="none" stroke={p.ink} strokeWidth="1" />
      ))}
      {/* Crescent moon, its dark side ruled. */}
      <g stroke={p.ink}>
        <circle cx="560" cy="80" r="34" fill={p.f('hm')} strokeWidth="1" />
        <path d="M560 46 A34 34 0 0 0 560 114 A26 34 0 0 1 560 46Z" fill={p.ink} opacity="0.9" />
      </g>
      {/* Hills, the domed observatory and its telescope. */}
      <g stroke={p.ink}>
        <path d="M0 330 Q300 280 620 315 T1200 300 V420 H0Z" fill={p.f('dm')} strokeWidth="1" />
        <path d="M0 360 Q400 330 800 350 T1200 345 V420 H0Z" fill={p.f('xm')} strokeWidth="0.8" />
        <rect x="840" y="252" width="220" height="90" fill={p.f('hm')} strokeWidth="1" />
        {[270, 290, 310, 330].map((y) => (
          <line key={y} x1="840" y1={y} x2="1060" y2={y} strokeWidth="0.5" />
        ))}
        <path d="M830 252 a120 110 0 0 1 240 0Z" fill={p.f('bm')} strokeWidth="1.1" />
        {[-0.6, -0.3, 0, 0.3, 0.6].map((t) => (
          <path
            key={t}
            d={`M${950 + t * 120} 252 Q${950 + t * 60} 160 950 142`}
            fill="none"
            strokeWidth="0.6"
          />
        ))}
        <path d="M938 150 l26 2 v100 h-26Z" fill={p.f('xd')} strokeWidth="0.9" />
        <g transform="rotate(-32 940 170)">
          <rect x="930" y="160" width="124" height="16" fill={p.f('hm')} strokeWidth="1" />
          <rect x="1050" y="157" width="10" height="22" fill="none" strokeWidth="1" />
        </g>
        <rect x="930" y="300" width="20" height="40" fill="#e9c77a" strokeWidth="1" />
        <rect x="0" y="380" width="1200" height="40" fill={p.f('xd')} strokeWidth="0" />
      </g>
    </>
  );
}

function ArchiveScene({ p }: { p: Plate }) {
  const depth = [0, 1, 2, 3, 4, 5];
  return (
    <>
      <rect width="1200" height="420" fill={p.paper} />
      <rect width="1200" height="420" fill={p.f('xm')} />
      <rect width="1200" height="420" fill={p.f('hd')} opacity="0.5" />
      {/* The lit end wall, then vaults stepping toward you. */}
      <rect x="512" y="240" width="176" height="130" fill={p.paper} stroke={p.ink} strokeWidth="1" />
      <rect x="512" y="240" width="176" height="130" fill={p.f('hl')} opacity="0.6" />
      {depth
        .slice()
        .reverse()
        .map((d) => {
          const s = 1 - d * 0.14;
          const w = 900 * s;
          const h = 360 * s;
          const x = 600 - w / 2;
          const y = 420 - h - d * 8;
          const band = 32 * s;
          const r = w / 2;
          const ry = h * 0.42;
          const spring = y + ry;
          const outer = `M${x - band / 2} ${y + h} V${spring} a${r + band / 2} ${ry + band / 2} 0 0 1 ${w + band} 0 V${y + h}`;
          const inner = `H${x + w - band / 2} V${spring} a${r - band / 2} ${ry - band / 2} 0 0 0 ${-(w - band)} 0 V${y + h}Z`;
          const stones = Array.from({ length: 13 }, (_, i) => {
            const a = Math.PI - (i / 12) * Math.PI;
            return (
              <line
                key={i}
                x1={600 + Math.cos(a) * (r - band / 2)}
                y1={spring - Math.sin(a) * (ry - band / 2)}
                x2={600 + Math.cos(a) * (r + band / 2)}
                y2={spring - Math.sin(a) * (ry + band / 2)}
              />
            );
          });
          return (
            <g key={d} stroke={p.ink} strokeWidth={0.6 + s * 0.6}>
              <path d={`${outer} ${inner}`} fill={p.paper} />
              <path d={`${outer} ${inner}`} fill={p.f(d % 2 ? 'dl' : 'sl')} />
              <g strokeWidth="0.6">{stones}</g>
            </g>
          );
        })}
      {/* Scroll racks along both walls: rolled ends with a spiral core. */}
      {[0, 1].map((side) =>
        Array.from({ length: 4 }, (_, row) => (
          <g key={`${side}-${row}`} stroke={p.ink}>
            <line
              x1={side === 0 ? 20 : 1020}
              y1={192 + row * 44}
              x2={side === 0 ? 180 : 1180}
              y2={192 + row * 44}
              strokeWidth="2"
            />
            {Array.from({ length: 7 }, (_, col) => {
              const x = side === 0 ? 40 + col * 22 + row * 6 : 1160 - col * 22 - row * 6;
              const y = 180 + row * 44;
              return (
                <g key={col}>
                  <circle cx={x} cy={y} r="9" fill={p.paper} strokeWidth="1" />
                  <circle cx={x} cy={y} r="4.5" fill="none" strokeWidth="0.6" />
                  <circle cx={x + 1} cy={y} r="1.6" fill="none" strokeWidth="0.5" />
                </g>
              );
            })}
          </g>
        )),
      )}
      <g stroke={p.ink} strokeWidth="0.8">
        <path d="M0 380 H1200 V420 H0Z" fill={p.paper} />
        <path d="M0 380 H1200 V420 H0Z" fill={p.f('dm')} />
        {Array.from({ length: 9 }, (_, i) => (
          <line key={i} x1={600} y1={370} x2={-200 + i * 200} y2={420} />
        ))}
      </g>
    </>
  );
}

const SCENES: Record<SceneKind, (props: { p: Plate }) => ReactNode> = {
  atrium: AtriumScene,
  library: LibraryScene,
  agora: AgoraScene,
  scriptorium: ScriptoriumScene,
  observatory: ObservatoryScene,
  archive: ArchiveScene,
};

// Paper tone and ink per plate: warm toned papers in brown ink, the night
// sky as blue paper engraved in pale ink.
const STOCK: Record<SceneKind, { paper: string; ink: string }> = {
  atrium: { paper: '#ecd8ae', ink: '#2e1d0f' },
  library: { paper: '#d8bd8f', ink: '#24160b' },
  agora: { paper: '#ead7af', ink: '#2e1d0f' },
  scriptorium: { paper: '#dcc195', ink: '#24160b' },
  observatory: { paper: '#1c2342', ink: '#e8dcbc' },
  archive: { paper: '#e2cda3', ink: '#2a1b0e' },
};

interface SceneProps {
  kind: SceneKind;
  className?: string;
}

/** An engraved backdrop for one room; decorative, so hidden from screen readers. */
export function Scene({ kind, className }: SceneProps) {
  const uid = useId().replace(/:/g, '');
  const id = (fill: Fill) => `${fill}-${uid}`;
  const { paper, ink } = STOCK[kind];
  const plate: Plate = { f: (fill) => `url(#${id(fill)})`, ink, paper };
  const Body = SCENES[kind];
  return (
    <svg
      viewBox="0 0 1200 420"
      preserveAspectRatio="xMidYMid slice"
      className={`scene-art ${className ?? ''}`}
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <Hatches id={id} ink={ink} />
      </defs>
      <Body p={plate} />
      {/* Plate mark: a ruled border just inside the edge. */}
      <rect x="6" y="6" width="1188" height="408" fill="none" stroke={ink} strokeWidth="1.2" opacity="0.55" />
    </svg>
  );
}
