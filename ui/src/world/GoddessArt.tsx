// The agents as illustrated goddesses: head-and-shoulders portraits in the same
// editorial illustration language as the personas (natural proportions, real
// eyes with irises and lashes, flat colour with one soft shadow tone, hairline
// linework only), made a little more refined: gold, veils, laurels, stars.
// Drawn on a 200 x 200 canvas and cropped to a circle; below ~48px the fine
// details (lashes, barbs, folds) are left out so small marks stay clean.

import { useId, type ReactNode } from 'react';
import { cn } from '../lib/cn';

export type GoddessId = 'atrium' | 'library' | 'agora' | 'scriptorium' | 'observatory' | 'archive';

const LINE = 'rgba(74, 58, 46, 0.45)';
const GOLD = '#c9a03f';
const GOLD_LIGHT = '#e6c878';
const GOLD_DARK = '#9c7a2c';
const NAVY = '#24466b';

interface Skin {
  base: string;
  shade: string;
  lip: string;
  blush: string;
}

const SKIN: Record<string, Skin> = {
  fair: { base: '#f4dcc8', shade: '#e6c0a6', lip: '#c47a70', blush: '#ef9f92' },
  warm: { base: '#ecc7a6', shade: '#d9aa86', lip: '#b96f60', blush: '#e5937e' },
  olive: { base: '#dcab82', shade: '#c78f66', lip: '#a8634f', blush: '#d98468' },
  brown: { base: '#b9825a', shade: '#a06a45', lip: '#8f4f3d', blush: '#c06a52' },
  deep: { base: '#7a4a2e', shade: '#653a22', lip: '#6a3527', blush: '#9a5038' },
};

// ------------------------------------------------------------------ the face

interface FaceProps {
  skin: Skin;
  iris: string;
  brow: string;
  detail: boolean;
  /** 0 calm, 1 open smile. */
  smile?: number;
  /** Eyes glance a little toward the viewer's left (negative) or right. */
  gaze?: number;
}

function Eye({ cx, iris, gaze, detail, side }: { cx: number; iris: string; gaze: number; detail: boolean; side: -1 | 1 }) {
  const cy = 86;
  const ix = cx + gaze * 1.4;
  return (
    <g>
      {/* Almond white, then iris, pupil and a catch light. */}
      <path d={`M${cx - 7.2} ${cy} Q${cx} ${cy - 5.6} ${cx + 7.2} ${cy} Q${cx} ${cy + 3.8} ${cx - 7.2} ${cy} Z`} fill="#fbf8f3" />
      <circle cx={ix} cy={cy - 0.4} r="3.7" fill={iris} />
      <circle cx={ix} cy={cy - 0.4} r="1.75" fill="#1e1612" />
      <circle cx={ix + 1.2} cy={cy - 1.7} r="0.95" fill="#ffffff" />
      {/* Upper lid with lashes flicking outward; a faint lower lid. */}
      <path
        d={`M${cx - 7.6} ${cy + 0.2} Q${cx} ${cy - 6.4} ${cx + 7.6} ${cy + 0.2}`}
        stroke="#2b211c"
        strokeWidth={detail ? 1.5 : 2}
        fill="none"
        strokeLinecap="round"
      />
      {detail ? (
        <>
          <path
            d={`M${cx + side * 7.4} ${cy} q${side * 2.2} -1.4 ${side * 3.2} -3.2 M${cx + side * 5.8} ${cy - 2.6} q${side * 1.6} -1.6 ${side * 2.2} -3.4`}
            stroke="#2b211c"
            strokeWidth="0.9"
            fill="none"
            strokeLinecap="round"
          />
          <path d={`M${cx - 5.6} ${cy + 2.6} Q${cx} ${cy + 4.4} ${cx + 5.6} ${cy + 2.6}`} stroke={LINE} strokeWidth="0.6" fill="none" />
        </>
      ) : null}
    </g>
  );
}

function Face({ skin, iris, brow, detail, smile = 0.35, gaze = 0 }: FaceProps) {
  const lift = smile * 2.2;
  return (
    <g>
      {/* Neck with a soft shadow under the jaw. */}
      <path d="M89 108 L88 136 Q100 141 112 136 L111 108 Z" fill={skin.base} />
      <path d="M89 110 Q100 122 111 110 L111 118 Q100 128 89 118 Z" fill={skin.shade} />
      {/* Ears. */}
      <ellipse cx="73" cy="89" rx="4" ry="7" fill={skin.shade} />
      <ellipse cx="127" cy="89" rx="4" ry="7" fill={skin.shade} />
      {/* Face: a tapered oval, shaded on the side away from the light. */}
      <path d="M74 82 Q73 104 86 114 Q100 122 114 114 Q127 104 126 82 Q125 53 100 52 Q75 53 74 82 Z" fill={skin.base} />
      <path d="M112 55 Q126 64 126 82 Q127 104 114 114 Q107 119 101 120 Q118 104 118 82 Q118 64 112 55 Z" fill={skin.shade} opacity="0.5" />
      {/* Cheeks: the faintest warmth. */}
      <ellipse cx="85" cy="99" rx="7" ry="4.2" fill={skin.blush} opacity="0.16" />
      <ellipse cx="115" cy="99" rx="7" ry="4.2" fill={skin.blush} opacity="0.12" />
      {/* Brows. */}
      <path d="M80 77 Q87 72.5 94 76" stroke={brow} strokeWidth="2.2" fill="none" strokeLinecap="round" />
      <path d="M106 76 Q113 72.5 120 77" stroke={brow} strokeWidth="2.2" fill="none" strokeLinecap="round" />
      <Eye cx={87.5} iris={iris} gaze={gaze} detail={detail} side={-1} />
      <Eye cx={112.5} iris={iris} gaze={gaze} detail={detail} side={1} />
      {/* Nose: one soft stroke and a nostril shadow. */}
      <path d="M101 88 Q104.5 97 101.5 101" stroke={skin.shade} strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M96 102 Q100 104 104 102" stroke={skin.shade} strokeWidth="1.2" fill="none" strokeLinecap="round" />
      {/* Mouth: full lips with a gentle smile. */}
      <path
        d={`M91.5 ${108 - lift * 0.5} Q96 ${106} 100 107 Q104 106 108.5 ${108 - lift * 0.5} Q100 ${113 + smile * 1.4} 91.5 ${108 - lift * 0.5} Z`}
        fill={skin.lip}
      />
      <path
        d={`M91.5 ${108 - lift * 0.5} Q100 ${109.6 + smile * 1.6} 108.5 ${108 - lift * 0.5}`}
        stroke="#6b3a30"
        strokeWidth="0.8"
        fill="none"
        strokeLinecap="round"
      />
      {smile > 0.5 ? <path d="M94 109.6 Q100 112.4 106 109.6 L106 110.4 Q100 112.8 94 110.4 Z" fill="#ffffff" opacity="0.85" /> : null}
    </g>
  );
}

// ------------------------------------------------------------------ dress

function Chiton({ fill, shade, detail, children }: { fill: string; shade: string; detail: boolean; children?: ReactNode }) {
  return (
    <g>
      <path d="M22 210 Q26 158 66 144 Q84 138 90 132 L110 132 Q116 138 134 144 Q174 158 178 210 Z" fill={fill} />
      {/* Shadow side and drapery folds. */}
      <path d="M130 144 Q170 158 178 210 L150 210 Q150 170 130 144 Z" fill={shade} opacity="0.55" />
      <path d="M90 132 Q100 156 110 132 L106 132 Q100 148 94 132 Z" fill={shade} opacity="0.6" />
      {detail ? (
        <g stroke={shade} strokeWidth="1.2" fill="none" strokeLinecap="round" opacity="0.9">
          <path d="M70 160 Q76 180 72 205" />
          <path d="M84 158 Q88 182 86 206" />
          <path d="M118 160 Q114 182 117 206" />
          <path d="M60 170 Q62 188 58 208" />
        </g>
      ) : null}
      {children}
    </g>
  );
}

function Clasp({ x, y, r = 4.6 }: { x: number; y: number; r?: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r={r} fill={GOLD} />
      <circle cx={x - r * 0.3} cy={y - r * 0.3} r={r * 0.35} fill={GOLD_LIGHT} />
    </g>
  );
}

// ------------------------------------------------------------------ the six

function Juno({ detail }: { detail: boolean }) {
  const hair = '#2a1d18';
  return (
    <g>
      {/* Peacock feather rising behind her right shoulder. */}
      <g>
        <path d="M150 210 Q154 140 146 70" stroke="#5f6b4a" strokeWidth="2" fill="none" />
        {detail
          ? Array.from({ length: 16 }, (_, i) => {
              const y = 80 + i * 8;
              return (
                <path
                  key={i}
                  d={`M${148 - i * 0.2} ${y} q-9 -3 -13 -9 M${148 - i * 0.2} ${y} q9 -3 13 -9`}
                  stroke="#4f8f8a"
                  strokeWidth="0.8"
                  opacity="0.7"
                  fill="none"
                />
              );
            })
          : null}
        <ellipse cx="146" cy="66" rx="13" ry="17" fill="#3f7f86" />
        <ellipse cx="146" cy="68" rx="8.6" ry="11.5" fill={GOLD_LIGHT} />
        <ellipse cx="146" cy="69" rx="5.6" ry="7.6" fill="#2f8a8c" />
        <ellipse cx="146" cy="70" rx="3.2" ry="4.6" fill={NAVY} />
      </g>
      {/* Sheer veil falling behind her. */}
      <path d="M62 64 Q100 30 138 64 Q156 120 150 190 L50 190 Q44 120 62 64 Z" fill="#f6f1e6" opacity="0.55" />
      {/* Hair: swept up into a crown of a bun. */}
      <path d="M70 92 Q64 60 84 46 Q100 38 116 46 Q136 60 130 92 Q128 74 118 64 Q100 58 82 64 Q72 74 70 92 Z" fill={hair} />
      <ellipse cx="100" cy="36" rx="20" ry="13" fill={hair} />
      <Chiton fill="#24466b" shade="#1a3352" detail={detail}>
        <Clasp x={68} y={147} />
        <Clasp x={132} y={147} />
        <path d="M88 133 Q100 150 112 133" stroke={GOLD} strokeWidth="2" fill="none" />
      </Chiton>
      <Face skin={SKIN.fair} iris="#5a3b26" brow="#2a1d18" detail={detail} smile={0.4} />
      {/* Front of the hair: soft waves framing the brow. */}
      <path d="M74 80 Q74 56 100 52 Q126 56 126 80 Q122 66 110 62 Q100 66 90 61 Q78 66 74 80 Z" fill={hair} />
      {detail ? <path d="M84 60 Q92 58 98 63 M104 61 Q112 58 120 64" stroke="#4a3221" strokeWidth="1" fill="none" /> : null}
      {/* Gold diadem with a navy jewel. */}
      <path d="M76 60 Q100 44 124 60 L118 46 L109 52 L100 38 L91 52 L82 46 Z" fill={GOLD} />
      <path d="M78 60 Q100 47 122 60" stroke={GOLD_DARK} strokeWidth="1.2" fill="none" />
      <circle cx="100" cy="50" r="3.4" fill={NAVY} />
      <circle cx="99" cy="49" r="1" fill="#9cc0ee" />
      {/* Pearl earrings. */}
      <circle cx="72.5" cy="99" r="2.6" fill="#f7f3ea" stroke="#d9cfbd" strokeWidth="0.6" />
      <circle cx="127.5" cy="99" r="2.6" fill="#f7f3ea" stroke="#d9cfbd" strokeWidth="0.6" />
    </g>
  );
}

function Athena({ detail }: { detail: boolean }) {
  const hair = '#5a3b26';
  const bronze = '#b5874a';
  return (
    <g>
      {/* Long hair falling behind her shoulders. */}
      <path d="M70 80 Q62 120 66 160 L134 160 Q138 120 130 80 Z" fill="#4a3020" />
      <Chiton fill="#efe8da" shade="#d9cdb6" detail={detail}>
        {/* Gold collar, scalloped like a small aegis. */}
        <path d="M74 142 Q100 160 126 142 Q118 156 100 160 Q82 156 74 142 Z" fill={GOLD} />
        {detail
          ? [80, 88, 96, 104, 112, 120].map((x) => (
              <circle key={x} cx={x} cy={148 + Math.abs(100 - x) * -0.08 + 4} r="2" fill={GOLD_DARK} />
            ))
          : null}
      </Chiton>
      {/* Olive sprig at her shoulder. */}
      <g>
        <path d="M44 196 Q58 168 74 150" stroke="#6b7a4e" strokeWidth="2.2" fill="none" />
        {[0, 1, 2, 3, 4].map((i) => {
          const x = 48 + i * 6;
          const y = 188 - i * 9;
          return (
            <g key={i}>
              <ellipse cx={x - 5} cy={y - 2} rx="6" ry="2.4" fill="#7b8a5f" transform={`rotate(-35 ${x - 5} ${y - 2})`} />
              <ellipse cx={x + 4} cy={y + 2} rx="6" ry="2.4" fill="#8f9e70" transform={`rotate(25 ${x + 4} ${y + 2})`} />
            </g>
          );
        })}
      </g>
      <Face skin={SKIN.warm} iris="#6f7f56" brow="#4a3020" detail={detail} smile={0.25} gaze={-0.4} />
      {/* Hair at the temples, under the helmet. */}
      <path d="M74 84 Q72 64 82 58 L118 58 Q128 64 126 84 Q122 70 112 66 L88 66 Q78 70 74 84 Z" fill={hair} />
      {/* Bronze helmet pushed up on her head, with a navy crest. */}
      <path d="M68 62 Q70 22 100 18 Q130 22 132 62 Q122 54 100 54 Q78 54 68 62 Z" fill={bronze} />
      <path d="M112 22 Q130 28 132 62 Q124 56 116 55 Q120 40 112 22 Z" fill="#8f6a38" opacity="0.7" />
      <path d="M78 58 Q86 50 96 55 M104 55 Q114 50 122 58" stroke="#6e4f28" strokeWidth="2.2" fill="none" />
      <path d="M70 62 Q100 50 130 62" stroke={GOLD_LIGHT} strokeWidth="1.4" fill="none" opacity="0.8" />
      <path d="M100 18 Q60 0 44 40 Q70 18 100 26 Z" fill={NAVY} />
      <path d="M100 18 Q74 -2 52 26" stroke="#3b628f" strokeWidth="1.2" fill="none" opacity={detail ? 1 : 0} />
    </g>
  );
}

function Nora({ detail }: { detail: boolean }) {
  const hair = '#2b1d16';
  const curls: Array<[number, number, number]> = [
    [72, 70, 12], [76, 54, 12], [90, 44, 12], [106, 42, 12], [122, 50, 12], [130, 66, 11],
    [70, 88, 10], [131, 86, 10], [68, 104, 9], [133, 104, 9], [72, 118, 8], [129, 120, 8],
  ];
  return (
    <g>
      {curls.map(([x, y, r], i) => (
        <circle key={`b${i}`} cx={x} cy={y} r={r + 2} fill="#21160f" />
      ))}
      <Chiton fill="#efe8da" shade="#d6c8ad" detail={detail}>
        {/* Coral sash across the body. */}
        <path d="M52 156 Q100 150 150 196 L138 208 Q96 168 46 172 Z" fill="#d9735b" />
        <Clasp x={66} y={148} r={4} />
      </Chiton>
      <Face skin={SKIN.brown} iris="#4a2d1a" brow="#2b1d16" detail={detail} smile={0.75} gaze={0.3} />
      {/* Curls framing the face. */}
      {curls.map(([x, y, r], i) => (
        <circle key={`f${i}`} cx={x} cy={y} r={r} fill={hair} />
      ))}
      {detail
        ? curls.map(([x, y, r], i) => (
            <path key={`s${i}`} d={`M${x - r * 0.5} ${y} q${r * 0.5} ${-r * 0.6} ${r * 0.9} 0`} stroke="#4a3221" strokeWidth="1" fill="none" />
          ))
        : null}
      <path d="M78 66 Q90 56 100 60 Q112 54 124 66 Q114 62 100 66 Q88 62 78 66 Z" fill={hair} />
      {/* Gold ribbon fillet. */}
      <path d="M72 62 Q100 48 128 62" stroke={GOLD} strokeWidth="4" fill="none" strokeLinecap="round" />
      {/* A quill tucked behind her ear. */}
      <g transform="rotate(-28 132 84)">
        <path d="M132 112 L132 52" stroke="#8a7a60" strokeWidth="1.4" />
        <path d="M132 54 Q144 66 140 96 Q134 100 132 104 Q130 80 132 54 Z" fill="#fbf8f1" />
        {detail ? <path d="M133 62 l6 4 M133 70 l7 4 M133 78 l6 4 M133 86 l5 3" stroke="#d9cfbd" strokeWidth="0.8" /> : null}
      </g>
    </g>
  );
}

function Star({ x, y, r }: { x: number; y: number; r: number }) {
  const points = Array.from({ length: 8 }, (_, i) => {
    const a = (Math.PI / 4) * i - Math.PI / 2;
    const rad = i % 2 === 0 ? r : r * 0.4;
    return `${x + Math.cos(a) * rad},${y + Math.sin(a) * rad}`;
  }).join(' ');
  return <polygon points={points} fill="#eef2f7" stroke="#a9b6c6" strokeWidth="0.6" />;
}

function Vera({ detail }: { detail: boolean }) {
  const hair = '#8b6a45';
  return (
    <g>
      {/* Low knot at the nape. */}
      <ellipse cx="100" cy="122" rx="20" ry="11" fill="#6b4f33" />
      <Chiton fill="#a9c1da" shade="#89a6c4" detail={detail}>
        {/* A tiny gold balance on a fine chain. */}
        <path d="M86 134 Q100 150 114 134" stroke={GOLD} strokeWidth="0.9" fill="none" />
        <g transform="translate(100 152)">
          <path d="M0 -4 L0 8 M-9 0 L9 0" stroke={GOLD_DARK} strokeWidth="1.4" />
          <path d="M-9 0 L-12 6 L-6 6 Z M9 0 L6 6 L12 6 Z" fill={GOLD} />
          <circle cx="0" cy="-4" r="1.6" fill={GOLD} />
        </g>
      </Chiton>
      <Face skin={SKIN.fair} iris="#5f7f9c" brow="#6b4f33" detail={detail} smile={0.3} gaze={-0.2} />
      {/* Centre-parted waves drawn back. */}
      <path d="M74 90 Q68 56 100 48 Q132 56 126 90 Q124 72 114 66 Q106 62 100 62 Q94 62 86 66 Q76 72 74 90 Z" fill={hair} />
      <path d="M100 50 L100 58" stroke="#6b4f33" strokeWidth="1.2" />
      {detail ? <path d="M90 56 Q80 64 77 78 M110 56 Q120 64 123 78" stroke="#6b4f33" strokeWidth="1" fill="none" /> : null}
      {/* Circlet of small silver stars. */}
      <path d="M74 66 Q100 46 126 66" stroke="#c9d3df" strokeWidth="1.6" fill="none" />
      {[
        [78, 62, 4.5],
        [88, 55, 5],
        [100, 51, 6],
        [112, 55, 5],
        [122, 62, 4.5],
      ].map(([x, y, r]) => (
        <Star key={x} x={x} y={y} r={detail ? r : r * 1.2} />
      ))}
    </g>
  );
}

function Cleo({ detail }: { detail: boolean }) {
  const hair = '#6b3f26';
  return (
    <g>
      <Chiton fill="#f5f3ee" shade="#ddd7cb" detail={detail}>
        {/* Navy border along the neckline. */}
        <path d="M66 145 Q84 139 90 133 Q100 152 110 133 Q116 139 134 145" stroke={NAVY} strokeWidth="4" fill="none" />
        {/* A scroll resting at her shoulder. */}
        <g transform="rotate(-38 58 168)">
          <rect x="30" y="160" width="58" height="16" rx="8" fill="#efe1bf" />
          <ellipse cx="88" cy="168" rx="5" ry="8" fill="#e0cc9e" />
          <ellipse cx="88" cy="168" rx="2" ry="3.4" fill="#c4ad79" />
          {detail ? <path d="M36 165 L80 165 M36 171 L74 171" stroke="#c4ad79" strokeWidth="0.8" /> : null}
        </g>
      </Chiton>
      <Face skin={SKIN.olive} iris="#6a4a2a" brow="#4a2a18" detail={detail} smile={0.45} gaze={0.4} />
      {/* Short soft waves. */}
      <path d="M72 96 Q64 56 100 48 Q136 56 128 96 Q126 74 116 66 Q104 70 94 64 Q80 70 72 96 Z" fill={hair} />
      <path d="M72 96 Q70 106 76 112 Q74 100 76 92 Z M128 96 Q130 106 124 112 Q126 100 124 92 Z" fill={hair} />
      {detail ? <path d="M86 58 Q96 56 102 64 M106 58 Q116 58 120 66" stroke="#8b5a3a" strokeWidth="1" fill="none" /> : null}
      {/* Gold laurel wreath. */}
      {[-1, 1].map((side) =>
        [0, 1, 2, 3, 4].map((i) => {
          const t = i / 4;
          const x = 100 + side * (12 + t * 18);
          const y = 50 + t * 20;
          return (
            <ellipse
              key={`${side}-${i}`}
              cx={x}
              cy={y}
              rx="6.2"
              ry="2.6"
              fill={i % 2 ? GOLD : GOLD_LIGHT}
              transform={`rotate(${side * (20 + t * 40)} ${x} ${y})`}
            />
          );
        }),
      )}
    </g>
  );
}

// The Agora is drawn after someone real: fair, warm skin; thick, very fluffy
// black hair parted in the middle and falling to both sides; thick brows,
// long lashes, a cute round button nose, rosy red lips and a big warm smile.
const AGORA_SKIN: Skin = { base: '#f5dcc7', shade: '#e6bea3', lip: '#c8323f', blush: '#f0857e' };
const AGORA_HAIR = '#1a1311';
const AGORA_SHEEN = '#4a3328';

// Soft clouds of hair: (x, y, r) circles that together make the volume.
const HAIR_CLOUD: Array<[number, number, number]> = [
  // Crown and top.
  [100, 46, 26], [80, 50, 22], [120, 50, 22], [66, 62, 20], [134, 62, 20],
  // Sides by the temples and cheeks.
  [60, 80, 19], [140, 80, 19], [57, 100, 19], [143, 100, 19],
  // Falling past the jaw to the shoulders, widest at the bottom.
  [58, 120, 20], [142, 120, 20], [56, 140, 21], [144, 140, 21],
  [60, 160, 21], [140, 160, 21], [66, 176, 18], [134, 176, 18],
];

function AgoraFace({ detail }: { detail: boolean }) {
  const skin = AGORA_SKIN;
  return (
    <g>
      <path d="M89 108 L88 136 Q100 141 112 136 L111 108 Z" fill={skin.base} />
      <path d="M89 110 Q100 122 111 110 L111 118 Q100 128 89 118 Z" fill={skin.shade} />
      {/* A soft, slightly round face. */}
      <path d="M74 82 Q73 104 86 115 Q100 123 114 115 Q127 104 126 82 Q125 53 100 52 Q75 53 74 82 Z" fill={skin.base} />
      <path d="M113 56 Q126 64 126 82 Q127 104 114 115 Q107 120 101 121 Q118 104 118 82 Q118 64 113 56 Z" fill={skin.shade} opacity="0.4" />
      {/* Rosy cheeks, lifted by the smile. */}
      <ellipse cx="84.5" cy="99.5" rx="6.6" ry="3.8" fill={skin.blush} opacity="0.2" />
      <ellipse cx="115.5" cy="99.5" rx="6.6" ry="3.8" fill={skin.blush} opacity="0.17" />
      {/* Thick, softly arched brows. */}
      <path d="M78.5 77.5 Q85 70.5 94.5 73.8 Q95.2 76.4 93.8 76.6 Q86 74.6 80 78.8 Z" fill={AGORA_HAIR} />
      <path d="M121.5 77.5 Q115 70.5 105.5 73.8 Q104.8 76.4 106.2 76.6 Q114 74.6 120 78.8 Z" fill={AGORA_HAIR} />
      <AgoraEye cx={87.5} side={-1} detail={detail} />
      <AgoraEye cx={112.5} side={1} detail={detail} />
      {/* A cute button nose: a short bridge and a round tip. */}
      <path d="M101.5 88 Q103 94 102.6 97.5" stroke={skin.shade} strokeWidth="1.3" fill="none" strokeLinecap="round" />
      <ellipse cx="100" cy="100" rx="5" ry="3.9" fill={skin.shade} opacity="0.45" />
      <ellipse cx="99.2" cy="98.9" rx="2.2" ry="1.6" fill="#fff4ea" opacity="0.35" />
      <path d="M95.4 101.6 Q97 103.4 98.6 102.4 M101.4 102.4 Q103 103.4 104.6 101.6" stroke="#b98a72" strokeWidth="1" fill="none" strokeLinecap="round" />
      {/* A big, warm smile: rosy red lips parted over a row of teeth. */}
      <path d="M91 107.6 Q95.5 105.4 100 106.4 Q104.5 105.4 109 107.6 Q105.6 116.4 100 116.6 Q94.4 116.4 91 107.6 Z" fill={skin.lip} />
      <path d="M92.8 108.4 Q100 107.4 107.2 108.4 Q104.6 111.4 100 111.6 Q95.4 111.4 92.8 108.4 Z" fill="#fffaf5" />
      <path d="M91 107.6 Q95.5 105.4 100 106.4 Q104.5 105.4 109 107.6" stroke="#9a2633" strokeWidth="0.8" fill="none" strokeLinecap="round" />
      <path d="M96.4 114.4 Q100 115.4 103.6 114.4" stroke="#f3a2a6" strokeWidth="1" fill="none" strokeLinecap="round" opacity="0.8" />
      {/* Smile creases at the corners. */}
      <path d="M89.4 106.2 Q89.8 108.4 91.2 109.2 M110.6 106.2 Q110.2 108.4 108.8 109.2" stroke={skin.shade} strokeWidth="0.8" fill="none" strokeLinecap="round" />
    </g>
  );
}

/** A smiling eye: lifted lower lid, a dark iris and long lashes. */
function AgoraEye({ cx, side, detail }: { cx: number; side: -1 | 1; detail: boolean }) {
  const cy = 86.5;
  return (
    <g>
      <path d={`M${cx - 7} ${cy} Q${cx} ${cy - 5.6} ${cx + 7} ${cy} Q${cx} ${cy + 2.6} ${cx - 7} ${cy} Z`} fill="#fbf8f3" />
      <circle cx={cx} cy={cy - 0.8} r="3.6" fill="#2f2019" />
      <circle cx={cx} cy={cy - 0.8} r="1.8" fill="#120c0a" />
      <circle cx={cx + 1.3} cy={cy - 2.1} r="1" fill="#ffffff" />
      {/* Heavy upper lid line. */}
      <path d={`M${cx - 7.6} ${cy + 0.4} Q${cx} ${cy - 6.8} ${cx + 7.8} ${cy - 0.2}`} stroke="#1a1311" strokeWidth={detail ? 2.1 : 2.6} fill="none" strokeLinecap="round" />
      {/* Lashes, longest at the outer corner. */}
      <path
        d={`M${cx + side * 7.4} ${cy - 0.6} q${side * 2.6} -0.6 ${side * 3.8} -3.2 M${cx + side * 5.4} ${cy - 3.4} q${side * 1.8} -0.8 ${side * 2.4} -3`}
        stroke="#1a1311"
        strokeWidth={detail ? 1 : 1.4}
        fill="none"
        strokeLinecap="round"
      />
      {/* The smile lifts the lower lid. */}
      <path d={`M${cx - 5.6} ${cy + 2.4} Q${cx} ${cy + 0.4} ${cx + 5.6} ${cy + 2.4}`} stroke="#b98a72" strokeWidth="0.8" fill="none" strokeLinecap="round" />
    </g>
  );
}

function Agora({ detail }: { detail: boolean }) {
  return (
    <g>
      {/* The crowd she speaks for: faint figures in the disc. */}
      <g opacity="0.14" fill={NAVY}>
        {[
          [24, 70, 1],
          [44, 40, 0.8],
          [160, 36, 0.8],
          [180, 70, 1],
        ].map(([x, y, s]) => (
          <g key={x} transform={`translate(${x} ${y}) scale(${s})`}>
            <circle cx="0" cy="-10" r="7" />
            <path d="M-13 16 Q-12 0 0 0 Q12 0 13 16 Z" />
          </g>
        ))}
      </g>
      {/* The volume of her hair, behind everything. */}
      <g fill={AGORA_HAIR}>
        {HAIR_CLOUD.map(([x, y, r]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r={r} />
        ))}
        <path d="M44 120 Q46 70 100 34 Q154 70 156 120 L158 186 L42 186 Z" />
      </g>
      {detail ? (
        <g stroke={AGORA_SHEEN} strokeWidth="1.6" fill="none" strokeLinecap="round" opacity="0.85">
          {/* Waves catching the light. */}
          <path d="M52 92 Q46 110 54 128 Q60 142 52 160" />
          <path d="M148 92 Q154 110 146 128 Q140 142 148 160" />
          <path d="M62 66 Q54 80 58 96" />
          <path d="M138 66 Q146 80 142 96" />
        </g>
      ) : null}
      <Chiton fill="#efe8da" shade="#d6c8ad" detail={detail}>
        {/* A deep rose himation over one shoulder. */}
        <path d="M22 210 Q24 162 70 144 Q96 150 128 206 L22 210 Z" fill="#a33a4a" />
        <path d="M70 144 Q96 150 128 206 L114 208 Q90 162 64 150 Z" fill="#7f2a3a" opacity="0.7" />
      </Chiton>
      {/* Hair falling over the front of both shoulders. */}
      <g fill={AGORA_HAIR}>
        <path d="M74 100 Q62 128 66 168 Q70 184 82 190 Q76 160 84 120 Z" />
        <path d="M126 100 Q138 128 134 168 Q130 184 118 190 Q124 160 116 120 Z" />
        <circle cx="70" cy="176" r="11" />
        <circle cx="130" cy="176" r="11" />
      </g>
      {/* An open hand, raised in welcome, inside the frame. */}
      <g transform="translate(-34 -26)">
        <path d="M150 236 Q150 184 155 162" stroke="#a33a4a" strokeWidth="16" strokeLinecap="round" fill="none" />
        <path d="M148 166 Q146 150 150 140 L154 140 L155 150 L157 136 L161 136 L161 150 L164 138 L168 139 L166 152 L170 146 L173 148 Q170 162 162 170 Q154 172 148 166 Z" fill={AGORA_SKIN.base} stroke={AGORA_SKIN.shade} strokeWidth="0.8" />
      </g>
      <AgoraFace detail={detail} />
      {/* The middle parting and the two curtains of hair framing her face. */}
      <g fill={AGORA_HAIR}>
        {/* Each side sweeps from the parting over the temple and down past the cheek. */}
        <path d="M100 50 Q90 52 84.5 60 Q78.5 68 77 81 Q75.5 94 77 108 L62 108 Q60 72 72 54 Q84 41 100 42 Z" />
        <path d="M100 50 Q110 52 115.5 60 Q121.5 68 123 81 Q124.5 94 123 108 L138 108 Q140 72 128 54 Q116 41 100 42 Z" />
        <path d="M100 47 Q91 50 85 57 Q79 64 77 74 Q83 62 91 57 Q96 54 100 54 Z" />
        <path d="M100 47 Q109 50 115 57 Q121 64 123 74 Q117 62 109 57 Q104 54 100 54 Z" />
      </g>
      {detail ? (
        <g stroke={AGORA_SHEEN} strokeWidth="1.1" fill="none" strokeLinecap="round" opacity="0.9">
          <path d="M96 46 Q86 50 80 62 Q76 72 76 84" />
          <path d="M104 46 Q114 50 120 62 Q124 72 124 84" />
        </g>
      ) : null}
      {/* Small gold studs. */}
      <circle cx="73" cy="100" r="2" fill={GOLD} />
      <circle cx="127" cy="100" r="2" fill={GOLD} />
    </g>
  );
}

const ART: Record<GoddessId, (props: { detail: boolean }) => ReactNode> = {
  atrium: Juno,
  library: Athena,
  agora: Agora,
  scriptorium: Nora,
  observatory: Vera,
  archive: Cleo,
};

const NAMES: Record<GoddessId, string> = {
  atrium: 'Juno',
  library: 'Athena',
  agora: 'the Agora',
  scriptorium: 'Nora',
  observatory: 'Vera',
  archive: 'Cleo',
};

interface GoddessPortraitProps {
  id: GoddessId;
  size?: number;
  className?: string;
}

/** An agent's illustrated portrait, cropped to a circle with a thin navy rim. */
export function GoddessPortrait({ id, size = 56, className }: GoddessPortraitProps) {
  const uid = useId().replace(/:/g, '');
  const detail = size >= 48;
  const Art = ART[id];
  return (
    <svg
      viewBox="0 0 200 200"
      width={size}
      height={size}
      className={cn('shrink-0', className)}
      role="img"
      aria-label={`Illustrated portrait of ${NAMES[id]}`}
    >
      <defs>
        <radialGradient id={`gd-${uid}`} cx="42%" cy="32%" r="78%">
          <stop offset="0" stopColor="#fbf6ea" />
          <stop offset="0.65" stopColor="#efe4cc" />
          <stop offset="1" stopColor="#e3d3b2" />
        </radialGradient>
        <clipPath id={`gc-${uid}`}>
          <circle cx="100" cy="100" r="99" />
        </clipPath>
      </defs>
      <g clipPath={`url(#gc-${uid})`}>
        <rect width="200" height="200" fill={`url(#gd-${uid})`} />
        {/* Framed close, so the face fills the portrait. */}
        <g transform="translate(100 104) scale(1.22) translate(-100 -92)">
          <Art detail={detail} />
        </g>
      </g>
      <circle cx="100" cy="100" r="98" fill="none" stroke={NAVY} strokeWidth={detail ? 2.4 : 5} />
    </svg>
  );
}
