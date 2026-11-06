// Nora's ideas drawn as engraved plates, in the same line language as the room
// backdrops (ruled sky, hatched shade, fluted columns), with the brand's own
// colours on the things that matter. The scene is picked from the idea's
// words: a counter and menu board, a queue, a phone with the app, a car at the
// drive-thru, a family table, a burger box, fries, a cup… Drawn in code, so
// every idea gets a picture that fits instead of a stranger's photo.

import { useId, type ReactNode } from 'react';

type Fill = 'hl' | 'hm' | 'dl' | 'dm' | 'dd' | 'vm' | 'xm' | 'xd';

interface Plate {
  f: (fill: Fill) => string;
  ink: string;
  paper: string;
  brand: string;
  second: string;
}

function Hatches({ id, ink }: { id: (fill: Fill) => string; ink: string }) {
  const line = (fill: Fill, gap: number, width: number, angle: number) => (
    <pattern key={fill} id={id(fill)} width={gap} height={gap} patternUnits="userSpaceOnUse" patternTransform={`rotate(${angle})`}>
      <line x1="0" y1={gap / 2} x2={gap} y2={gap / 2} stroke={ink} strokeWidth={width} />
    </pattern>
  );
  const cross = (fill: Fill, gap: number, width: number) => (
    <pattern key={fill} id={id(fill)} width={gap} height={gap} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <line x1="0" y1={gap / 2} x2={gap} y2={gap / 2} stroke={ink} strokeWidth={width} />
      <line x1={gap / 2} y1="0" x2={gap / 2} y2={gap} stroke={ink} strokeWidth={width} />
    </pattern>
  );
  return (
    <>
      {line('hl', 5, 0.45, 0)}
      {line('hm', 3.2, 0.55, 0)}
      {line('dl', 4.5, 0.5, -45)}
      {line('dm', 3, 0.6, -45)}
      {line('dd', 2.1, 0.8, -45)}
      {line('vm', 3.2, 0.6, 90)}
      {cross('xm', 3.8, 0.5)}
      {cross('xd', 2.5, 0.7)}
    </>
  );
}

// --------------------------------------------------------------- the stage

function Sky({ p }: { p: Plate }) {
  return (
    <g>
      <rect width="400" height="300" fill={p.f('hl')} />
      <rect width="400" height="90" fill={p.f('hm')} opacity="0.7" />
      <circle cx="300" cy="78" r="26" fill={p.paper} stroke={p.ink} strokeWidth="0.9" />
      {Array.from({ length: 20 }, (_, i) => {
        const a = (i / 20) * Math.PI * 2;
        return <line key={i} x1={300 + Math.cos(a) * 31} y1={78 + Math.sin(a) * 31} x2={300 + Math.cos(a) * (i % 2 ? 40 : 46)} y2={78 + Math.sin(a) * (i % 2 ? 40 : 46)} stroke={p.ink} strokeWidth="0.6" />;
      })}
    </g>
  );
}

function Floor({ p }: { p: Plate }) {
  const lines: ReactNode[] = [];
  for (let i = -8; i <= 8; i += 1) lines.push(<line key={`r${i}`} x1={200 + i * 18} y1="330" x2={200 + i * 60} y2="500" />);
  for (let y = 340, step = 8; y < 500; step *= 1.25, y += step) lines.push(<line key={`h${y}`} x1="0" y1={y} x2="400" y2={y} />);
  return (
    <g>
      <rect y="330" width="400" height="170" fill={p.paper} />
      <g stroke={p.ink} strokeWidth="0.5" opacity="0.7">{lines}</g>
      <line x1="0" y1="330" x2="400" y2="330" stroke={p.ink} strokeWidth="1.2" />
    </g>
  );
}

function Column({ p, x, w = 30 }: { p: Plate; x: number; w?: number }) {
  return (
    <g stroke={p.ink}>
      <rect x={x} y="40" width={w} height="460" fill={p.paper} strokeWidth="1" />
      <rect x={x + w * 0.6} y="40" width={w * 0.4} height="460" fill={p.f('vm')} stroke="none" />
      {[0.22, 0.42, 0.6].map((t) => <line key={t} x1={x + w * t} y1="46" x2={x + w * t} y2="494" strokeWidth="0.5" />)}
      <rect x={x - 5} y="28" width={w + 10} height="12" fill={p.paper} strokeWidth="1" />
      <rect x={x - 5} y="28" width={w + 10} height="12" fill={p.f('hm')} />
    </g>
  );
}

// ----------------------------------------------------------------- objects

function MenuBoard({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1">
      <rect x="92" y="96" width="216" height="104" rx="4" fill={p.paper} />
      <rect x="92" y="96" width="216" height="22" fill={p.brand} />
      <rect x="92" y="96" width="216" height="22" fill={p.f('dl')} opacity="0.5" />
      {[0, 1, 2].map((col) => (
        <g key={col}>
          <rect x={104 + col * 68} y="126" width="56" height="34" rx="3" fill={p.f('xm')} />
          <line x1={104 + col * 68} y1="170" x2={146 + col * 68} y2="170" strokeWidth="1.6" />
          <rect x={150 + col * 68} y="164" width="12" height="10" rx="2" fill={p.second} />
          <line x1={104 + col * 68} y1="182" x2={136 + col * 68} y2="182" strokeWidth="0.7" />
        </g>
      ))}
    </g>
  );
}

function Counter({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1">
      <rect x="60" y="262" width="280" height="70" fill={p.paper} />
      <rect x="60" y="262" width="280" height="12" fill={p.brand} />
      <rect x="60" y="274" width="280" height="58" fill={p.f('dm')} />
      <rect x="250" y="236" width="40" height="26" rx="3" fill={p.paper} />
      <rect x="254" y="240" width="32" height="15" fill={p.f('xd')} />
    </g>
  );
}

function Person({ p, x, y, s = 1, tone = 'dm' as Fill }: { p: Plate; x: number; y: number; s?: number; tone?: Fill }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} stroke={p.ink} strokeWidth="1">
      <ellipse cx="2" cy="2" rx="22" ry="5" fill={p.f('hm')} stroke="none" />
      <path d="M-16 0 L-12 -58 Q0 -68 12 -58 L17 0Z" fill={p.paper} />
      <path d="M2 -62 L17 0 L5 0Z" fill={p.f(tone)} stroke="none" />
      <path d="M-5 -52 L-8 0 M4 -54 L3 0" strokeWidth="0.5" fill="none" />
      <circle cx="0" cy="-74" r="11" fill={p.paper} />
      <path d="M0 -85 A11 11 0 0 1 0 -63Z" fill={p.f('dm')} stroke="none" />
    </g>
  );
}

function Queue({ p }: { p: Plate }) {
  return (
    <g>
      <Person p={p} x={120} y={410} s={1.05} />
      <Person p={p} x={178} y={392} s={0.92} tone="dd" />
      <Person p={p} x={228} y={378} s={0.82} />
      <Person p={p} x={268} y={366} s={0.72} tone="dd" />
    </g>
  );
}

function Phone({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.2">
      {/* the hand */}
      <path d="M150 470 C140 420 146 380 168 360 L246 360 C262 380 266 430 258 470Z" fill={p.paper} />
      <path d="M150 470 C140 420 146 380 168 360 L180 360 C164 392 162 430 170 470Z" fill={p.f('dl')} stroke="none" />
      <rect x="160" y="200" width="88" height="176" rx="12" fill="#2a2420" />
      <rect x="167" y="214" width="74" height="148" rx="4" fill={p.paper} />
      <rect x="167" y="214" width="74" height="26" fill={p.brand} />
      <rect x="175" y="250" width="58" height="34" rx="4" fill={p.f('xm')} />
      <line x1="175" y1="294" x2="226" y2="294" strokeWidth="1.4" />
      <line x1="175" y1="304" x2="212" y2="304" strokeWidth="0.7" />
      <rect x="175" y="324" width="58" height="22" rx="11" fill={p.second} />
      <circle cx="204" cy="207" r="2" fill={p.paper} stroke="none" />
    </g>
  );
}

function Car({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.2">
      {/* drive-thru window */}
      <rect x="250" y="200" width="110" height="130" fill={p.paper} />
      <rect x="250" y="200" width="110" height="16" fill={p.brand} />
      <rect x="262" y="228" width="60" height="50" fill={p.f('xd')} />
      <rect x="262" y="278" width="60" height="6" fill={p.second} />
      {/* car */}
      <ellipse cx="160" cy="418" rx="128" ry="8" fill={p.f('hm')} stroke="none" />
      <path d="M40 410 L44 360 Q48 344 70 340 L110 300 Q118 292 132 292 L220 292 Q236 292 246 304 L272 340 Q292 344 296 362 L298 410Z" fill={p.paper} />
      <path d="M120 304 L214 304 L238 340 L100 340Z" fill={p.f('xm')} />
      <line x1="164" y1="304" x2="164" y2="340" />
      <path d="M44 380 L298 380" strokeWidth="0.6" />
      <rect x="44" y="384" width="254" height="24" fill={p.f('dm')} stroke="none" />
      {[94, 248].map((cx) => (
        <g key={cx}>
          <circle cx={cx} cy="410" r="24" fill="#2a2420" />
          <circle cx={cx} cy="410" r="10" fill={p.paper} />
        </g>
      ))}
      {/* an arm reaching for the bag */}
      <path d="M238 330 L262 300" strokeWidth="5" stroke={p.ink} />
      <rect x="258" y="282" width="18" height="22" rx="2" fill={p.brand} />
    </g>
  );
}

function Table({ p, food = true }: { p: Plate; food?: boolean }) {
  return (
    <g>
      <Person p={p} x={110} y={372} s={0.95} />
      <Person p={p} x={290} y={372} s={0.95} tone="dd" />
      <Person p={p} x={200} y={350} s={0.7} />
      <g stroke={p.ink} strokeWidth="1.1">
        <ellipse cx="200" cy="378" rx="150" ry="36" fill={p.paper} />
        <ellipse cx="200" cy="378" rx="150" ry="36" fill={p.f('hl')} />
        <path d="M60 384 L60 470 M340 384 L340 470 M200 414 L200 480" strokeWidth="3" />
        {food ? (
          <>
            <BurgerBox p={p} x={140} y={364} s={0.55} />
            <FriesCarton p={p} x={214} y={356} s={0.5} />
            <Cup p={p} x={262} y={354} s={0.5} />
          </>
        ) : (
          // Papers and a phone: the table talk is about the product, not lunch.
          <>
            <rect x="150" y="364" width="44" height="14" transform="rotate(-6 172 371)" fill={p.paper} />
            <rect x="214" y="362" width="18" height="26" rx="3" transform="rotate(8 223 375)" fill={p.brand} />
          </>
        )}
      </g>
    </g>
  );
}

function BurgerBox({ p, x = 150, y = 330, s = 1 }: { p: Plate; x?: number; y?: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} stroke={p.ink} strokeWidth="1.2">
      <ellipse cx="50" cy="62" rx="62" ry="10" fill={p.f('hm')} stroke="none" />
      <path d="M0 20 L100 20 L92 60 L8 60Z" fill={p.brand} />
      <path d="M0 20 L100 20 L92 60 L8 60Z" fill={p.f('dl')} opacity="0.55" />
      <path d="M-6 20 L50 -26 L106 20Z" fill={p.paper} />
      <path d="M50 -26 L106 20 L72 20Z" fill={p.f('dm')} stroke="none" />
      <path d="M30 40 Q50 28 70 40" fill="none" stroke={p.second} strokeWidth="4" />
    </g>
  );
}

function FriesCarton({ p, x = 280, y = 360, s = 1 }: { p: Plate; x?: number; y?: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} stroke={p.ink} strokeWidth="1.1">
      {[6, 14, 22, 30, 38, 46].map((fx, i) => (
        <rect key={fx} x={fx} y={-28 + (i % 3) * 6} width="7" height="46" fill={p.second} />
      ))}
      <path d="M0 4 L56 4 L50 64 L6 64Z" fill={p.brand} />
      <path d="M0 4 L56 4 L50 64 L6 64Z" fill={p.f('dl')} opacity="0.5" />
      <path d="M0 4 Q28 18 56 4" fill="none" />
    </g>
  );
}

function Cup({ p, x = 300, y = 350, s = 1 }: { p: Plate; x?: number; y?: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`} stroke={p.ink} strokeWidth="1.1">
      <line x1="34" y1="-22" x2="26" y2="8" strokeWidth="3" />
      <rect x="2" y="6" width="44" height="8" rx="2" fill={p.paper} />
      <path d="M4 14 L44 14 L38 80 L10 80Z" fill={p.paper} />
      <path d="M8 34 L40 34 L38 58 L10 58Z" fill={p.brand} />
      <path d="M30 14 L44 14 L38 80 L32 80Z" fill={p.f('dm')} stroke="none" />
    </g>
  );
}

function Clock({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.2">
      <circle cx="200" cy="150" r="54" fill={p.paper} />
      <circle cx="200" cy="150" r="54" fill={p.f('hl')} />
      <circle cx="200" cy="150" r="46" fill={p.paper} />
      {Array.from({ length: 12 }, (_, i) => {
        const a = (i / 12) * Math.PI * 2;
        return <line key={i} x1={200 + Math.cos(a) * 38} y1={150 + Math.sin(a) * 38} x2={200 + Math.cos(a) * 44} y2={150 + Math.sin(a) * 44} strokeWidth={i % 3 ? 0.8 : 2} />;
      })}
      <path d="M200 150 L200 118 M200 150 L224 162" strokeWidth="3" strokeLinecap="round" />
      <path d="M200 150 L200 104 A46 46 0 0 1 240 127Z" fill={p.brand} opacity="0.75" stroke="none" />
    </g>
  );
}

function Ball({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.1">
      <ellipse cx="318" cy="440" rx="30" ry="5" fill={p.f('hm')} stroke="none" />
      <circle cx="318" cy="410" r="28" fill={p.paper} />
      <polygon points="318,398 330,406 326,420 310,420 306,406" fill="#2a2420" />
      <path d="M318 398 L318 384 M330 406 L344 400 M326 420 L334 432 M310 420 L302 432 M306 406 L292 400" strokeWidth="0.8" />
      <path d="M318 382 A28 28 0 0 1 346 410 L330 410Z" fill={p.f('dm')} stroke="none" />
    </g>
  );
}

function Laptop({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.2">
      <rect x="70" y="300" width="260" height="14" fill={p.paper} />
      <rect x="70" y="314" width="260" height="120" fill={p.f('dl')} stroke="none" />
      <path d="M120 300 L136 210 L264 210 L280 300Z" fill="#2a2420" />
      <path d="M142 220 L258 220 L270 292 L130 292Z" fill={p.paper} />
      <rect x="150" y="232" width="50" height="10" fill={p.brand} stroke="none" />
      <line x1="150" y1="256" x2="246" y2="256" strokeWidth="0.7" />
      <line x1="146" y1="270" x2="236" y2="270" strokeWidth="0.7" />
    </g>
  );
}

function Bag({ p }: { p: Plate }) {
  return (
    <g stroke={p.ink} strokeWidth="1.2">
      <ellipse cx="315" cy="452" rx="40" ry="6" fill={p.f('hm')} stroke="none" />
      <path d="M285 360 L345 360 L352 450 L278 450Z" fill={p.paper} />
      <path d="M285 360 L345 360 L352 450 L278 450Z" fill={p.f('xm')} opacity="0.4" />
      <path d="M296 360 Q315 332 334 360" fill="none" strokeWidth="2" />
      <rect x="290" y="392" width="50" height="22" fill={p.brand} />
      <path d="M330 360 L345 360 L352 450 L338 450Z" fill={p.f('dm')} stroke="none" />
    </g>
  );
}

function Temple({ p }: { p: Plate }) {
  const columns = [130, 160, 190, 220, 250];
  return (
    <g stroke={p.ink} strokeWidth="0.8" opacity="0.85">
      <rect x="122" y="214" width="156" height="70" fill={p.f('xd')} />
      {columns.map((x) => (
        <g key={x}>
          <rect x={x} y="214" width="18" height="70" fill={p.paper} />
          <rect x={x + 11} y="214" width="7" height="70" fill={p.f('vm')} stroke="none" />
        </g>
      ))}
      <rect x="114" y="200" width="172" height="14" fill={p.paper} />
      <polygon points="108,200 200,160 292,200" fill={p.paper} />
      <polygon points="126,196 200,168 274,196" fill={p.f('dm')} />
      <rect x="104" y="284" width="192" height="8" fill={p.paper} />
      <rect x="96" y="292" width="208" height="8" fill={p.paper} />
    </g>
  );
}

// ------------------------------------------------------------------ scenes

type Hero = 'phone' | 'car' | 'table' | 'queue' | 'laptop' | 'burger' | 'product';
type Back = 'menu' | 'clock' | 'temple';
type Prop = 'fries' | 'cup' | 'ball' | 'bag' | 'burger' | null;

const HEROES: [RegExp, Hero][] = [
  [/\bapp\b|phone|order ahead|mobile|scan|notification|reward|points|deal on/i, 'phone'],
  [/drive|car\b|commute|truck|parking|road/i, 'car'],
  [/family|kids|table|dinner|share|friends|together|group/i, 'table'],
  [/queue|line\b|wait|crowd|counter|cashier/i, 'queue'],
  [/desk|office|laptop|work|shift|meeting/i, 'laptop'],
];
const BACKS: [RegExp, Back][] = [
  [/clock|minute|quick|fast|lunch break|time|hour/i, 'clock'],
  [/price|\$|value|cheap|budget|menu|deal|cost|afford/i, 'menu'],
];
const PROPS: [RegExp, Exclude<Prop, null>][] = [
  [/football|match|game|five-a-side|team|sport|soccer/i, 'ball'],
  [/fries/i, 'fries'],
  [/coffee|drink|cup|soda|shake|coke|latte/i, 'cup'],
  [/bag|delivery|takeaway|takeout|to go/i, 'bag'],
  [/burger|meal|food|bite|mac\b|nugget|sandwich/i, 'burger'],
];

/** The scene for an idea, from its words. Exported for tests and the download. */
const FOODISH = new Set(['food', 'drinks', 'coffee']);

export function sceneFor(text: string, category = 'food'): { hero: Hero; back: Back; prop: Prop } {
  const food = FOODISH.has(category);
  // Food brands default to a meal; everyone else to their own product on a plinth.
  let hero = HEROES.find(([re]) => re.test(text))?.[1] ?? (category === 'food' ? 'burger' : 'product');
  if (!food && hero === 'queue') hero = 'product';
  const back = BACKS.find(([re]) => re.test(text))?.[1] ?? (hero === 'queue' ? 'menu' : 'temple');
  let prop: Prop = PROPS.find(([re]) => re.test(text))?.[1] ?? (food ? 'fries' : null);
  if (!food && (prop === 'fries' || prop === 'burger' || prop === 'cup')) prop = null;
  if (category === 'drinks' || category === 'coffee') prop = prop === 'fries' ? 'cup' : prop;
  if (hero === 'burger' && prop === 'burger') prop = 'cup';
  if (hero === 'table') prop = null;
  return { hero, back: !food && back === 'menu' ? 'temple' : back, prop };
}

/** The brand's own product on a hatched plinth, by what it sells. */
function Product({ p, category }: { p: Plate; category: string }) {
  return (
    <g stroke={p.ink} strokeWidth="1.3">
      <rect x="130" y="380" width="140" height="70" fill={p.f('dm')} />
      <rect x="120" y="370" width="160" height="12" fill={p.paper} />
      {category === 'tech' ? (
        // A sleek device: a ring head on a slim handle, like a hair dryer or fan.
        <g>
          <rect x="190" y="262" width="22" height="108" rx="10" fill={p.brand} />
          <circle cx="201" cy="232" r="46" fill={p.paper} />
          <circle cx="201" cy="232" r="46" fill={p.f('hl')} />
          <circle cx="201" cy="232" r="26" fill={p.second} />
          <circle cx="201" cy="232" r="14" fill={p.paper} />
          <path d="M191 300 h22" />
        </g>
      ) : category === 'drinks' || category === 'coffee' ? (
        <g>
          <path d="M175 240 q0 -14 26 -14 q26 0 26 14 v122 q0 8 -26 8 q-26 0 -26 -8 z" fill={p.brand} />
          <rect x="175" y="280" width="52" height="34" fill={p.paper} />
          <path d="M180 297 q21 -10 42 0" stroke={p.brand} strokeWidth="3" fill="none" />
        </g>
      ) : category === 'beauty' ? (
        <g>
          <rect x="180" y="270" width="44" height="100" rx="8" fill={p.second} />
          <rect x="180" y="270" width="44" height="100" rx="8" fill={p.f('hl')} />
          <rect x="190" y="244" width="24" height="26" fill={p.brand} />
          <rect x="196" y="214" width="12" height="30" rx="6" fill={p.paper} />
        </g>
      ) : (
        // A branded box or shopping bag for everything else.
        <g>
          <path d="M160 290 h82 l8 80 h-98 z" fill={p.brand} />
          <path d="M183 290 q0 -34 18 -34 q18 0 18 34" fill="none" strokeWidth="3" />
          <rect x="176" y="318" width="50" height="22" fill={p.paper} />
        </g>
      )}
    </g>
  );
}

export interface IdeaArtProps {
  text: string;
  /** What the brand sells (food, drinks, tech, beauty…); food is the default. */
  category?: string;
  brand?: string | null;
  second?: string | null;
  className?: string;
  title?: string;
}

/** An engraved plate of the idea's scene, 4:5, in the brand's colours. */
export function IdeaArt({ text, category = 'food', brand, second, className, title }: IdeaArtProps) {
  const uid = useId().replace(/:/g, '');
  const id = (fill: Fill) => `${uid}-${fill}`;
  const p: Plate = {
    f: (fill) => `url(#${id(fill)})`,
    ink: '#2a2118',
    paper: '#f7f1e3',
    brand: brand || '#1d3f6e',
    second: second || '#e9c46a',
  };
  const { hero, back, prop } = sceneFor(text, category);
  return (
    <svg viewBox="0 0 400 500" className={className} role="img" aria-label={title ?? 'Illustration of the idea'} xmlns="http://www.w3.org/2000/svg">
      <defs>
        <Hatches id={id} ink={p.ink} />
      </defs>
      <rect width="400" height="500" fill={p.paper} />
      <Sky p={p} />
      {back === 'temple' && hero !== 'car' ? <Temple p={p} /> : null}
      <Floor p={p} />
      {back === 'menu' ? <MenuBoard p={p} /> : null}
      {back === 'clock' && hero !== 'car' ? <Clock p={p} /> : null}
      {hero === 'queue' ? <Counter p={p} /> : null}
      {hero === 'phone' ? <Phone p={p} /> : null}
      {hero === 'car' ? <Car p={p} /> : null}
      {hero === 'table' ? <Table p={p} food={FOODISH.has(category)} /> : null}
      {hero === 'queue' ? <Queue p={p} /> : null}
      {hero === 'laptop' ? <Laptop p={p} /> : null}
      {hero === 'burger' ? <BurgerBox p={p} x={120} y={330} s={1.6} /> : null}
      {hero === 'product' ? <Product p={p} category={category} /> : null}
      {prop === 'fries' ? <FriesCarton p={p} x={300} y={370} s={0.95} /> : null}
      {prop === 'cup' ? <Cup p={p} x={310} y={350} s={1} /> : null}
      {prop === 'ball' ? <Ball p={p} /> : null}
      {prop === 'bag' ? <Bag p={p} /> : null}
      {prop === 'burger' && hero !== 'burger' ? <BurgerBox p={p} x={282} y={392} s={0.7} /> : null}
      <Column p={p} x={0} w={26} />
      <Column p={p} x={374} w={26} />
      <rect x="0.5" y="0.5" width="399" height="499" fill="none" stroke={p.ink} strokeWidth="1" />
    </svg>
  );
}
