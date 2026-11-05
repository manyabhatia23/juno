// Painted room backdrops, drawn as SVG so they are original, crisp at any size
// and free to load. Each scene is a 1200x420 picture cropped to fill its box.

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

interface Ids {
  paint: string;
  soft: string;
  sky: string;
  glow: string;
  floor: string;
}

// Painterly clouds: blurred ellipses whose edges are pushed around by noise.
function Clouds({ ids, tones, y = 0 }: { ids: Ids; tones: [string, string, string]; y?: number }) {
  const [light, mid, shade] = tones;
  return (
    <g filter={`url(#${ids.paint})`} className="cloud-drift" transform={`translate(0 ${y})`}>
      <ellipse cx="220" cy="120" rx="260" ry="70" fill={mid} opacity="0.85" />
      <ellipse cx="180" cy="100" rx="190" ry="55" fill={light} />
      <ellipse cx="560" cy="70" rx="230" ry="50" fill={light} opacity="0.9" />
      <ellipse cx="620" cy="95" rx="200" ry="40" fill={shade} opacity="0.45" />
      <ellipse cx="980" cy="130" rx="280" ry="80" fill={mid} opacity="0.8" />
      <ellipse cx="1020" cy="105" rx="210" ry="60" fill={light} />
      <ellipse cx="400" cy="200" rx="300" ry="45" fill={light} opacity="0.55" />
      <ellipse cx="860" cy="215" rx="260" ry="38" fill={shade} opacity="0.35" />
    </g>
  );
}

// A classical temple front: steps, columns, entablature and pediment.
function Temple({
  x,
  base,
  width,
  columns,
  fill,
  shade,
}: {
  x: number;
  base: number;
  width: number;
  columns: number;
  fill: string;
  shade: string;
}) {
  const colW = width / (columns * 2 - 1);
  const colH = width * 0.42;
  const top = base - colH;
  return (
    <g>
      <rect x={x - 18} y={base} width={width + 36} height="10" fill={shade} />
      <rect x={x - 30} y={base + 10} width={width + 60} height="10" fill={fill} />
      {Array.from({ length: columns }, (_, i) => (
        <g key={i}>
          <rect x={x + i * colW * 2} y={top} width={colW} height={colH} fill={fill} />
          <rect x={x + i * colW * 2 + colW * 0.62} y={top} width={colW * 0.38} height={colH} fill={shade} opacity="0.55" />
        </g>
      ))}
      <rect x={x - 12} y={top - 16} width={width + 24} height="16" fill={fill} />
      <rect x={x - 12} y={top - 6} width={width + 24} height="4" fill={shade} opacity="0.6" />
      <polygon
        points={`${x - 20},${top - 16} ${x + width / 2},${top - 16 - width * 0.17} ${x + width + 20},${top - 16}`}
        fill={fill}
      />
      <polygon
        points={`${x + 10},${top - 20} ${x + width / 2},${top - 12 - width * 0.15} ${x + width - 10},${top - 20}`}
        fill={shade}
        opacity="0.35"
      />
    </g>
  );
}

function Cypress({ x, base, h, fill }: { x: number; base: number; h: number; fill: string }) {
  return <ellipse cx={x} cy={base - h / 2} rx={h * 0.11} ry={h / 2} fill={fill} />;
}

function AtriumScene({ ids }: { ids: Ids }) {
  return (
    <>
      <linearGradient id={ids.sky} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#d99d55" />
        <stop offset="0.45" stopColor="#f2cf8d" />
        <stop offset="1" stopColor="#fbeccb" />
      </linearGradient>
      <rect width="1200" height="420" fill={`url(#${ids.sky})`} />
      <circle cx="840" cy="250" r="190" fill={`url(#${ids.glow})`} />
      <Clouds ids={ids} tones={['#fff4da', '#f4cf8c', '#c98a48']} />
      {/* Aqueduct on the far hills. */}
      <path d="M0 300 Q 200 255 420 285 T 820 270 T 1200 290 V420 H0Z" fill="#c69a63" opacity="0.55" />
      <g fill="#d6b07a" opacity="0.8">
        <rect x="40" y="250" width="420" height="10" />
        {Array.from({ length: 10 }, (_, i) => (
          <path key={i} d={`M${48 + i * 42} 260 h34 v40 h-6 a11 13 0 0 0 -22 0 h-6z`} />
        ))}
      </g>
      <Temple x={640} base={300} width={300} columns={6} fill="#f6e7c8" shade="#cfae78" />
      <Cypress x={600} base={330} h={170} fill="#4f5b33" />
      <Cypress x={985} base={335} h={190} fill="#46522d" />
      <Cypress x={1030} base={340} h={150} fill="#56633a" />
      <Cypress x={140} base={345} h={130} fill="#56633a" />
      {/* Garden terrace and reflecting pool. */}
      <path d="M0 330 H1200 V420 H0Z" fill="#6c7442" />
      <path d="M0 330 H1200 V346 H0Z" fill="#e7d3a6" />
      <ellipse cx="790" cy="385" rx="300" ry="22" fill="#f3d9a0" opacity="0.7" />
      <ellipse cx="790" cy="385" rx="300" ry="22" fill={`url(#${ids.glow})`} opacity="0.6" />
    </>
  );
}

function LibraryScene({ ids }: { ids: Ids }) {
  const rand = seeded(7);
  const bays = [70, 340, 610, 880];
  const books: ReactNode[] = [];
  const spines = ['#6b2e1e', '#7c4a24', '#3f2a1a', '#8a6233', '#4d3020', '#5f3b1f', '#9b7442'];
  bays.forEach((bx) => {
    for (let shelf = 0; shelf < 5; shelf += 1) {
      let cx = bx + 26;
      const sy = 150 + shelf * 46;
      while (cx < bx + 224) {
        const w = 5 + rand() * 7;
        const h = 28 + rand() * 12;
        books.push(
          <rect
            key={`${bx}-${shelf}-${cx}`}
            x={cx}
            y={sy + 40 - h}
            width={w}
            height={h}
            fill={spines[Math.floor(rand() * spines.length)]}
          />,
        );
        cx += w + 1;
      }
    }
  });
  return (
    <>
      <rect width="1200" height="420" fill="#24150b" />
      <circle cx="600" cy="-40" r="520" fill={`url(#${ids.glow})`} opacity="0.55" />
      {/* Gilt lettering frieze. */}
      <rect x="0" y="40" width="1200" height="38" fill="#3b2616" />
      <text
        x="600"
        y="66"
        textAnchor="middle"
        fontFamily="Cinzel, serif"
        fontSize="20"
        letterSpacing="9"
        fill="#d9b268"
      >
        SAPIENTIA · VERITAS · FONTES · MEMORIA
      </text>
      {bays.map((bx) => (
        <g key={bx}>
          <path
            d={`M${bx} 400 V150 a125 70 0 0 1 250 0 V400Z`}
            fill="#1a0e06"
            stroke="#5a3a1f"
            strokeWidth="10"
          />
          {Array.from({ length: 5 }, (_, s) => (
            <rect key={s} x={bx + 20} y={190 + s * 46} width="210" height="6" fill="#5a3a1f" />
          ))}
        </g>
      ))}
      {books}
      {/* Gallery rail and floor. */}
      <rect x="0" y="122" width="1200" height="8" fill="#6d4826" />
      <rect x="0" y="392" width="1200" height="28" fill="#3b2616" />
      <rect x="0" y="0" width="1200" height="420" fill={`url(#${ids.floor})`} />
    </>
  );
}

function AgoraScene({ ids }: { ids: Ids }) {
  const people = [
    { x: 330, c: '#8a4b3a' },
    { x: 365, c: '#2f4d5c' },
    { x: 520, c: '#b0844a' },
    { x: 548, c: '#6b5a8a' },
    { x: 720, c: '#4f6a3e' },
    { x: 760, c: '#a35b45' },
    { x: 900, c: '#3d4f7a' },
  ];
  return (
    <>
      <linearGradient id={ids.sky} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#9fb9cf" />
        <stop offset="0.55" stopColor="#ecd6ad" />
        <stop offset="1" stopColor="#f7e6c3" />
      </linearGradient>
      <rect width="1200" height="420" fill={`url(#${ids.sky})`} />
      <circle cx="260" cy="230" r="170" fill={`url(#${ids.glow})`} />
      <Clouds ids={ids} tones={['#fffaf0', '#f1dcb4', '#9fb0c2']} y={-20} />
      {/* The stoa: a long colonnade closing the square. */}
      <rect x="60" y="170" width="1080" height="18" fill="#efe0c0" />
      <rect x="60" y="160" width="1080" height="10" fill="#d4b98b" />
      {Array.from({ length: 24 }, (_, i) => (
        <rect key={i} x={78 + i * 45} y="188" width="16" height="96" fill="#f4e6c7" />
      ))}
      <rect x="60" y="188" width="1080" height="96" fill="#7a5a36" opacity="0.18" />
      <rect x="40" y="284" width="1120" height="12" fill="#dcc398" />
      {/* Paved square in perspective. */}
      <path d="M0 296 H1200 V420 H0Z" fill="#e6cfa3" />
      {Array.from({ length: 13 }, (_, i) => (
        <line key={i} x1={600} y1={296} x2={-600 + i * 200} y2={420} stroke="#cdb184" strokeWidth="1.5" />
      ))}
      {[320, 350, 385].map((y) => (
        <line key={y} x1="0" y1={y} x2="1200" y2={y} stroke="#cdb184" strokeWidth="1.2" />
      ))}
      {/* The people, gathered in small groups. */}
      {people.map((p) => (
        <g key={p.x} transform={`translate(${p.x} 300)`}>
          <circle cx="0" cy="-34" r="7" fill="#5a3b25" />
          <path d="M-11 0 L-7 -26 Q0 -30 7 -26 L11 0Z" fill={p.c} />
        </g>
      ))}
      <rect x="0" y="0" width="1200" height="420" fill={`url(#${ids.floor})`} opacity="0.6" />
    </>
  );
}

function ScriptoriumScene({ ids }: { ids: Ids }) {
  return (
    <>
      <linearGradient id={ids.sky} x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#3a2414" />
        <stop offset="0.5" stopColor="#5b3a20" />
        <stop offset="1" stopColor="#3a2414" />
      </linearGradient>
      <rect width="1200" height="420" fill={`url(#${ids.sky})`} />
      {/* Tall arched window with morning light. */}
      <path d="M470 330 V140 a130 120 0 0 1 260 0 V330Z" fill="#ffe7b4" />
      <path d="M470 330 V140 a130 120 0 0 1 260 0 V330Z" fill={`url(#${ids.glow})`} />
      <g stroke="#3a2414" strokeWidth="7">
        <line x1="600" y1="22" x2="600" y2="330" />
        <line x1="470" y1="200" x2="730" y2="200" />
        <line x1="470" y1="265" x2="730" y2="265" />
      </g>
      <path d="M470 330 V140 a130 120 0 0 1 260 0 V330Z" fill="none" stroke="#2a180c" strokeWidth="14" />
      <polygon points="470,330 730,330 980,420 220,420" fill="#ffe2a0" opacity="0.18" />
      {/* Desk, open book, quill and candle. */}
      <rect x="180" y="330" width="840" height="20" fill="#2a180c" />
      <rect x="180" y="350" width="840" height="70" fill="#1f1209" />
      <path d="M470 330 Q530 300 600 322 Q670 300 730 330Z" fill="#f6e6c2" />
      <line x1="600" y1="322" x2="600" y2="330" stroke="#bfa27a" strokeWidth="2" />
      {[0, 1, 2, 3].map((i) => (
        <line key={i} x1={500} y1={316 + i * 3} x2={585} y2={316 + i * 3 + 4} stroke="#c7ad86" strokeWidth="1" />
      ))}
      <path d="M760 330 Q800 240 870 200 Q815 260 772 330Z" fill="#f7efe0" />
      <circle cx="320" cy="250" r="90" fill={`url(#${ids.glow})`} />
      <rect x="312" y="282" width="16" height="48" fill="#f3e3c3" />
      <path d="M320 262 Q312 274 320 284 Q328 274 320 262Z" fill="#ffcf6b" />
      <rect x="296" y="326" width="48" height="6" fill="#8a6233" />
    </>
  );
}

function ObservatoryScene({ ids }: { ids: Ids }) {
  const rand = seeded(42);
  const stars = Array.from({ length: 110 }, (_, i) => ({
    x: rand() * 1200,
    y: rand() * 290,
    r: rand() * 1.6 + 0.3,
    d: (rand() * 4).toFixed(2),
    i,
  }));
  return (
    <>
      <linearGradient id={ids.sky} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#0f1229" />
        <stop offset="0.6" stopColor="#2a2e5c" />
        <stop offset="1" stopColor="#7a5670" />
      </linearGradient>
      <rect width="1200" height="420" fill={`url(#${ids.sky})`} />
      {stars.map((s) => (
        <circle
          key={s.i}
          cx={s.x}
          cy={s.y}
          r={s.r}
          fill="#fff6dc"
          style={{ animation: `twinkle 3.5s ${s.d}s ease-in-out infinite` }}
        />
      ))}
      {/* A constellation traced in gilt. */}
      <polyline
        points="180,90 250,60 320,95 300,150 380,170"
        fill="none"
        stroke="#d9b268"
        strokeWidth="1"
        opacity="0.7"
      />
      {[
        [180, 90],
        [250, 60],
        [320, 95],
        [300, 150],
        [380, 170],
      ].map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="3" fill="#ffe6a8" />
      ))}
      <circle cx="560" cy="80" r="34" fill="#f7ecd0" />
      <circle cx="574" cy="72" r="32" fill="#1a1e40" opacity="0.85" />
      {/* Hills, the domed observatory and its telescope. */}
      <path d="M0 330 Q300 280 620 315 T1200 300 V420 H0Z" fill="#231b33" />
      <rect x="840" y="250" width="220" height="90" fill="#3a3150" />
      <path d="M830 252 a120 110 0 0 1 240 0Z" fill="#4c4168" />
      <path d="M940 150 l24 2 v100 h-24Z" fill="#1a1630" />
      <rect x="930" y="160" width="120" height="16" fill="#c9a25c" transform="rotate(-32 940 170)" />
      <rect x="930" y="300" width="20" height="40" fill="#ffd27a" opacity="0.85" />
      <rect x="0" y="340" width="1200" height="80" fill="#17122a" />
    </>
  );
}

function ArchiveScene({ ids }: { ids: Ids }) {
  const rand = seeded(11);
  const depth = [0, 1, 2, 3, 4, 5];
  return (
    <>
      <rect width="1200" height="420" fill="#8f7a5c" />
      <circle cx="600" cy="230" r="220" fill={`url(#${ids.glow})`} />
      {/* Vaults receding toward a lit end wall. */}
      {depth
        .slice()
        .reverse()
        .map((d) => {
          const s = 1 - d * 0.14;
          const w = 900 * s;
          const h = 360 * s;
          const x = 600 - w / 2;
          const y = 420 - h - d * 8;
          const tone = 160 + d * 14;
          return (
            <path
              key={d}
              d={`M${x} ${y + h} V${y + h * 0.42} a${w / 2} ${h * 0.42} 0 0 1 ${w} 0 V${y + h}`}
              fill="none"
              stroke={`rgb(${tone + 40}, ${tone + 25}, ${tone})`}
              strokeWidth={36 * s}
            />
          );
        })}
      <rect x="520" y="250" width="160" height="110" fill="#ffe2a8" opacity="0.65" />
      {/* Scroll racks along both walls. */}
      {[0, 1].map((side) =>
        Array.from({ length: 4 }, (_, row) =>
          Array.from({ length: 7 }, (_, col) => {
            const x = side === 0 ? 40 + col * 22 + row * 6 : 1160 - col * 22 - row * 6;
            const y = 180 + row * 44;
            return (
              <circle
                key={`${side}-${row}-${col}`}
                cx={x}
                cy={y}
                r={8 + rand() * 2}
                fill={rand() > 0.5 ? '#e9d6ae' : '#d6bd8e'}
                stroke="#7a6142"
                strokeWidth="1.5"
              />
            );
          }),
        ),
      )}
      <path d="M0 380 H1200 V420 H0Z" fill="#6d5a40" />
      <rect x="0" y="0" width="1200" height="420" fill={`url(#${ids.floor})`} opacity="0.7" />
    </>
  );
}

const SCENES: Record<SceneKind, (props: { ids: Ids }) => ReactNode> = {
  atrium: AtriumScene,
  library: LibraryScene,
  agora: AgoraScene,
  scriptorium: ScriptoriumScene,
  observatory: ObservatoryScene,
  archive: ArchiveScene,
};

const GLOW: Record<SceneKind, string> = {
  atrium: '#fff7de',
  library: '#f2c77a',
  agora: '#fff3d4',
  scriptorium: '#fff1c8',
  observatory: '#c9a25c',
  archive: '#fff0c8',
};

interface SceneProps {
  kind: SceneKind;
  className?: string;
}

/** A painted backdrop for one room; decorative, so hidden from screen readers. */
export function Scene({ kind, className }: SceneProps) {
  const uid = useId().replace(/:/g, '');
  const ids: Ids = {
    paint: `paint-${uid}`,
    soft: `soft-${uid}`,
    sky: `sky-${uid}`,
    glow: `glow-${uid}`,
    floor: `floor-${uid}`,
  };
  const Body = SCENES[kind];
  return (
    <svg
      viewBox="0 0 1200 420"
      preserveAspectRatio="xMidYMid slice"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <filter id={ids.paint} x="-20%" y="-50%" width="140%" height="200%">
          <feTurbulence type="fractalNoise" baseFrequency="0.011 0.02" numOctaves="3" seed="3" />
          <feDisplacementMap in="SourceGraphic" scale="46" />
          <feGaussianBlur stdDeviation="7" />
        </filter>
        <radialGradient id={ids.glow}>
          <stop offset="0" stopColor={GLOW[kind]} stopOpacity="0.95" />
          <stop offset="1" stopColor={GLOW[kind]} stopOpacity="0" />
        </radialGradient>
        <linearGradient id={ids.floor} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#000" stopOpacity="0.25" />
          <stop offset="0.35" stopColor="#000" stopOpacity="0" />
          <stop offset="0.8" stopColor="#000" stopOpacity="0" />
          <stop offset="1" stopColor="#000" stopOpacity="0.35" />
        </linearGradient>
      </defs>
      <Body ids={ids} />
    </svg>
  );
}
