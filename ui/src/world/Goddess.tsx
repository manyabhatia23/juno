// The agents as classical marble busts: white stone on a navy ground with a
// thin beige rim. Each goddess carries the attribute of her work: Juno's
// diadem, veil and peacock feather; Athena's helmet and olive; Nora's ribbon
// and quill; Vera's balance; Cleo's laurel and scroll. Original drawings.
// Modelling is done with soft, blurred shadow and light shapes so the stone
// reads as carved rather than outlined. Below about 48px the fine carving is
// left out so the silhouette stays clean.

import { useId, type ReactNode } from 'react';
import { cn } from '../lib/cn';

export type GoddessId = 'atrium' | 'library' | 'scriptorium' | 'observatory' | 'archive';

const NAVY = '#13284a';
const NAVY_DEEP = '#0d1d36';
const BEIGE = '#e6d9bf';
const SHADOW = '#56657d';
const CARVE = '#8a95a6';

interface Ids {
  marble: string;
  hair: string;
  round: string;
  ground: string;
  gold: string;
  clip: string;
  veil: string;
  glow: string;
  blur: string;
  blurSoft: string;
}

interface Part {
  ids: Ids;
  detail: boolean;
}

const FACE =
  'M100 52 C119 52 128 67 128 85 C128 104 120 120 107 127 C103 129 97 129 93 127 C80 120 72 104 72 85 C72 67 81 52 100 52 Z';

/** Soft shading: blurred when there is room for detail, plain when tiny. */
function Shade({ ids, detail, d, fill = SHADOW, opacity }: Part & { d: string; fill?: string; opacity: number }) {
  return <path d={d} fill={fill} opacity={opacity} filter={detail ? `url(#${ids.blur})` : undefined} />;
}

// ------------------------------------------------------------ shared carving

/** Shoulders in a chiton, with a himation swept over the left shoulder. */
function Drapery(p: Part) {
  const { ids, detail } = p;
  const body =
    'M14 214 C18 182 40 164 72 157 C84 154 92 152 100 152 C108 152 116 154 128 157 C160 164 182 182 186 214 Z';
  return (
    <g>
      <path d={body} fill={`url(#${ids.marble})`} />
      <path d={body} fill={`url(#${ids.round})`} />
      {/* the himation: a heavier cloth from the left shoulder across the chest */}
      <path
        d="M24 196 C40 172 62 162 86 166 C108 170 130 186 152 214 L98 214 C86 202 60 194 26 204 Z"
        fill={`url(#${ids.marble})`}
      />
      {detail ? (
        <>
          {/* folds as soft valleys and ridges of light */}
          <Shade {...p} d="M80 162 C86 176 82 194 76 214 L84 214 C88 196 90 178 86 162 Z" opacity={0.32} />
          <Shade {...p} d="M112 162 C118 178 122 196 126 214 L134 214 C128 194 122 176 116 160 Z" opacity={0.3} />
          <Shade {...p} d="M40 190 C58 176 78 170 98 172 C80 176 60 184 46 196 Z" opacity={0.35} />
          <Shade {...p} d="M60 202 C76 190 96 184 116 188 C96 190 78 196 66 206 Z" opacity={0.3} />
          <Shade {...p} d="M128 184 C140 192 148 202 154 214 L146 214 C142 204 136 194 128 184 Z" opacity={0.28} />
          <Shade {...p} d="M92 166 C96 180 96 196 94 214 L100 214 C102 196 100 180 96 166 Z" fill="#ffffff" opacity={0.55} />
          <Shade {...p} d="M52 184 C66 176 84 174 100 176 C84 178 68 182 56 190 Z" fill="#ffffff" opacity={0.6} />
          <Shade {...p} d="M150 176 C160 184 168 196 172 210 L166 210 C162 198 156 186 150 176 Z" opacity={0.3} />
        </>
      ) : null}
      {/* neckline of the chiton */}
      <Shade {...p} d="M80 158 C88 168 112 168 120 158 C112 163 88 163 80 158 Z" opacity={0.45} />
    </g>
  );
}

function Neck(p: Part) {
  const { ids } = p;
  const d = 'M87 114 C87 130 85 144 80 158 C92 164 108 164 120 158 C115 144 113 130 113 114 Z';
  return (
    <g>
      <path d={d} fill={`url(#${ids.marble})`} />
      <path d={d} fill={`url(#${ids.round})`} />
      {/* the jaw's shadow falling on the neck, and the turn of the neck */}
      <Shade {...p} d="M86 120 C92 134 108 134 114 120 C112 134 106 140 100 140 C94 140 88 134 86 120 Z" opacity={0.42} />
      <Shade {...p} d="M108 128 C110 140 112 150 116 158 L120 158 C116 146 114 134 113 120 Z" opacity={0.35} />
    </g>
  );
}

interface FaceProps extends Part {
  smile?: number;
}

/** A calm classical face: heavy-lidded almond eyes with no pupils, straight nose, full lips. */
function Face(p: FaceProps) {
  const { ids, detail, smile = 0 } = p;
  const s = smile * 1.4;
  return (
    <g>
      <path d={FACE} fill={`url(#${ids.marble})`} />
      <path d={FACE} fill={`url(#${ids.round})`} />
      {/* modelling: temples, eye sockets, the shaded cheek and jaw */}
      <Shade {...p} d="M75 74 C78 66 84 62 88 62 C84 70 80 76 76 82 Z" opacity={0.3} />
      <Shade {...p} d="M124 74 C122 66 116 62 112 62 C116 70 120 76 124 82 Z" opacity={0.38} />
      <Shade {...p} d="M80 84 C84 78 94 78 98 84 C94 88 84 88 80 84 Z" opacity={0.42} />
      <Shade {...p} d="M102 84 C106 78 116 78 120 84 C116 88 106 88 102 84 Z" opacity={0.5} />
      <Shade {...p} d="M112 98 C120 96 126 92 127 86 C127 104 120 118 108 126 C114 116 116 106 112 98 Z" opacity={0.42} />
      <Shade {...p} d="M92 104 C96 109 104 109 108 104 C105 108 103 110 100 110 C97 110 95 108 92 104 Z" opacity={0.5} />
      <Shade {...p} d="M93 119 C97 122 103 122 107 119 C104 123 96 123 93 119 Z" opacity={0.45} />
      {/* light on the brow, the bridge of the nose, cheek and chin */}
      <Shade {...p} d="M86 64 C92 58 108 58 114 64 C108 70 92 70 86 64 Z" fill="#ffffff" opacity={0.7} />
      <Shade {...p} d="M98 84 C99 92 100 98 101 104 L98 104 C97 98 97 90 98 84 Z" fill="#ffffff" opacity={0.75} />
      <Shade {...p} d="M80 96 C84 92 90 94 90 100 C86 104 82 102 80 96 Z" fill="#ffffff" opacity={0.55} />
      <Shade {...p} d="M95 124 C98 122 102 122 105 124 C102 126 98 126 95 124 Z" fill="#ffffff" opacity={0.6} />
      {/* brows: a carved ridge rather than painted hair */}
      <path d="M80 80 C86 76 93 76 97 79" fill="none" stroke={CARVE} strokeWidth="1.1" strokeLinecap="round" opacity="0.8" />
      <path d="M103 79 C107 76 114 76 120 80" fill="none" stroke={CARVE} strokeWidth="1.1" strokeLinecap="round" opacity="0.8" />
      {/* eyes: lids carved over a blank eyeball */}
      <path d="M82 89 C85 85.6 92 85.6 96 89 C92 91.4 86 91.4 82 89 Z" fill="#e3dfd7" />
      <path d="M104 89 C108 85.6 115 85.6 118 89 C114 91.4 108 91.4 104 89 Z" fill="#dad7d0" />
      <path d="M81.5 89 C85 84.6 92 84.6 96.5 89 C92 87 86 87 81.5 89 Z" fill={SHADOW} opacity="0.55" />
      <path d="M103.5 89 C108 84.6 115 84.6 118.5 89 C114 87 108 87 103.5 89 Z" fill={SHADOW} opacity="0.65" />
      {detail ? (
        <>
          <path d="M83 90.6 C87 92.4 92 92.4 95.5 90.6" fill="none" stroke={CARVE} strokeWidth="0.7" opacity="0.7" />
          <path d="M104.5 90.6 C108 92.4 113 92.4 117 90.6" fill="none" stroke={CARVE} strokeWidth="0.7" opacity="0.7" />
        </>
      ) : null}
      {/* nose: one long line from the brow, with the shaded side plane */}
      <path d="M101.5 88 C102.4 95 103.4 100 105 104 C103 106.4 99 106.6 96 105.4" fill="none" stroke={CARVE} strokeWidth="0.9" strokeLinecap="round" opacity="0.75" />
      {/* lips: full and calm, with the corners lifted for a smile */}
      <path
        d={`M91 ${115.5 - s} C95 113 98 113.2 100 114.2 C102 113.2 105 113 109 ${115.5 - s} C104 117 96 117 91 ${115.5 - s} Z`}
        fill="#cfc8be"
      />
      <path d={`M92.5 ${116 - s * 0.5} C96 120.4 104 120.4 107.5 ${116 - s * 0.5} C104 117.6 96 117.6 92.5 ${116 - s * 0.5} Z`} fill="#e6e0d7" />
      <path d={`M91 ${115.5 - s} C96 117.2 104 117.2 109 ${115.5 - s}`} fill="none" stroke="#7d8798" strokeWidth="0.9" strokeLinecap="round" />
      {detail ? (
        <>
          <path d="M74 70 C80 78 78 86 84 96" fill="none" stroke="#cdd2d9" strokeWidth="0.5" opacity="0.8" />
          <path d="M120 100 C114 106 118 112 112 120" fill="none" stroke="#cdd2d9" strokeWidth="0.5" opacity="0.7" />
        </>
      ) : null}
    </g>
  );
}

/** A carved mass of hair: the stone, its shading, then the chiselled grooves. */
function Hair({ ids, detail, d, grooves = [] }: Part & { d: string; grooves?: string[] }) {
  return (
    <g>
      <path d={d} fill={`url(#${ids.hair})`} />
      <path d={d} fill={`url(#${ids.round})`} />
      {detail ? (
        <g fill="none" strokeLinecap="round">
          {grooves.map((g) => (
            <g key={g}>
              <path d={g} stroke={SHADOW} strokeWidth="1.6" opacity="0.38" filter={`url(#${ids.blurSoft})`} />
              <path d={g} stroke="#ffffff" strokeWidth="0.8" opacity="0.55" transform="translate(-0.8 -0.6)" />
            </g>
          ))}
        </g>
      ) : null}
    </g>
  );
}

// -------------------------------------------------------------- the goddesses

/** Juno, queen of the gods: tall diadem, piled hair under a falling veil, a peacock feather. */
function Juno(p: Part) {
  const { ids, detail } = p;
  return (
    <g>
      {/* peacock feather rising behind the right shoulder */}
      <path d="M146 176 C146 136 144 100 137 64" fill="none" stroke={BEIGE} strokeWidth="1.5" />
      {detail ? (
        <g stroke="#cdbf9f" strokeWidth="0.6" opacity="0.65">
          {Array.from({ length: 14 }, (_, i) => {
            const y = 74 + i * 7;
            const x = 138.4 + i * 0.6;
            return <path key={i} d={`M${x} ${y} q-6 -3 -10 -2 M${x} ${y} q6 -4 10 -4`} fill="none" />;
          })}
        </g>
      ) : null}
      <g transform="translate(136 58) rotate(-10)">
        <ellipse rx="11" ry="15.5" fill="#2c6873" />
        <ellipse rx="7.6" ry="11" cy="1.4" fill={BEIGE} />
        <ellipse rx="5" ry="7.4" cy="2.4" fill={NAVY} />
        <ellipse rx="2.2" ry="3.4" cy="1.6" fill="#2c6873" />
      </g>
      {/* the veil, from the crown down behind the shoulders */}
      <path
        d="M66 64 C62 38 82 26 100 26 C118 26 138 38 134 64 C142 98 150 132 160 166 L40 166 C50 132 58 98 66 64 Z"
        fill={`url(#${ids.veil})`}
      />
      {detail ? (
        <>
          <Shade {...p} d="M66 78 C62 108 56 136 48 164 L56 164 C62 136 68 108 70 80 Z" opacity={0.22} />
          <Shade {...p} d="M134 78 C138 108 146 136 154 164 L146 164 C140 136 134 108 130 80 Z" opacity={0.3} />
        </>
      ) : null}
      <Drapery {...p} />
      <Neck {...p} />
      {/* hair piled high behind the diadem */}
      <ellipse cx="100" cy="30" rx="18" ry="12" fill={`url(#${ids.hair})`} />
      <ellipse cx="100" cy="30" rx="18" ry="12" fill={`url(#${ids.round})`} />
      {detail ? (
        <path d="M86 28 C92 21 108 21 114 28 M88 34 C94 28 106 28 112 34" fill="none" stroke={SHADOW} strokeWidth="1.1" opacity="0.4" />
      ) : null}
      <Face {...p} smile={1} />
      {/* waves drawn back from the face under the diadem */}
      <Hair
        {...p}
        d="M72 86 C69 70 76 58 92 55 C84 61 80 69 80 79 C78 82 76 84 72 86 Z M128 86 C131 70 124 58 108 55 C116 61 120 69 120 79 C122 82 124 84 128 86 Z"
        grooves={['M74 79 C76 70 81 63 87 59', 'M126 79 C124 70 119 63 113 59', 'M76 84 C77 76 80 70 84 66', 'M124 84 C123 76 120 70 116 66']}
      />
      {/* stephane: the tall crescent diadem, with an engraved border and a navy jewel */}
      <path
        d="M70 60 C75 37 90 28 100 28 C110 28 125 37 130 60 C122 52 112 49 100 49 C88 49 78 52 70 60 Z"
        fill={`url(#${ids.gold})`}
      />
      <Shade {...p} d="M112 34 C122 40 128 50 130 60 C124 54 118 51 112 50 Z" fill="#8c6f3f" opacity={0.35} />
      {detail ? (
        <g fill="none" stroke="#a88a55" strokeWidth="0.8">
          <path d="M75 55 C83 44 117 44 125 55" />
          <path d="M80 50 L84 42 M90 47 L92 37 M110 47 L108 37 M120 50 L116 42" />
        </g>
      ) : null}
      <ellipse cx="100" cy="40" rx="3.2" ry="3.8" fill={NAVY} />
      <ellipse cx="99" cy="39" rx="1" ry="1.2" fill="#ffffff" opacity="0.6" />
    </g>
  );
}

/** Athena: a Corinthian helmet pushed back, its crest sweeping behind; long hair; an olive sprig. */
function Athena(p: Part) {
  const { ids, detail } = p;
  const dome =
    'M68 64 C64 40 80 26 100 26 C120 26 136 40 132 64 C124 56 113 52 100 52 C87 52 76 56 68 64 Z';
  return (
    <g>
      {/* crest: horsehair rising from the helmet and falling behind to the right */}
      <path
        d="M78 34 C84 14 112 8 130 18 C146 28 152 46 156 70 C146 52 136 40 120 34 C108 30 92 30 78 34 Z"
        fill={`url(#${ids.gold})`}
      />
      <Shade {...p} d="M128 24 C142 32 150 48 156 70 C148 54 140 42 128 36 Z" fill="#8c6f3f" opacity={0.4} />
      {detail ? (
        <g fill="none" stroke="#a88a55" strokeWidth="0.7" opacity="0.85">
          {[0, 1, 2, 3, 4, 5, 6].map((i) => (
            <path key={i} d={`M${84 + i * 8} ${30 - i * 1.4} C${92 + i * 9} ${24 - i} ${110 + i * 6} ${26 + i * 2} ${126 + i * 4} ${36 + i * 4.5}`} />
          ))}
        </g>
      ) : null}
      {/* long hair falling below the helmet onto the shoulders */}
      <Hair
        {...p}
        d="M70 78 C66 104 64 132 60 160 L84 158 C82 134 80 106 79 82 Z M130 78 C134 104 136 132 140 160 L116 158 C118 134 120 106 121 82 Z"
        grooves={[
          'M70 94 C68 116 66 136 64 154', 'M75 90 C73 114 72 134 71 154', 'M80 96 C78 116 78 136 78 154',
          'M130 94 C132 116 134 136 136 154', 'M125 90 C127 114 128 134 129 154', 'M120 96 C122 116 122 136 122 154',
        ]}
      />
      <Drapery {...p} />
      <Neck {...p} />
      <Face {...p} smile={0.2} />
      <Hair
        {...p}
        d="M72 84 C70 72 76 62 86 58 C81 66 79 74 79 82 Z M128 84 C130 72 124 62 114 58 C119 66 121 74 121 82 Z"
        grooves={['M74 78 C75 70 79 64 84 61', 'M126 78 C125 70 121 64 116 61']}
      />
      {/* the helmet, pushed back: dome, eye-slits, nose guard and cheek pieces turned up */}
      <path d={dome} fill={`url(#${ids.marble})`} />
      <path d={dome} fill={`url(#${ids.round})`} />
      <Shade {...p} d="M112 30 C126 36 134 48 132 64 C128 52 120 42 112 38 Z" opacity={0.4} />
      <path d="M78 44 C82 39.5 90 39.5 94 44 C90 47 82 47 78 44 Z" fill={NAVY} opacity="0.75" />
      <path d="M106 44 C110 39.5 118 39.5 122 44 C118 47 110 47 106 44 Z" fill={NAVY} opacity="0.8" />
      <path d="M97.5 42 L102.5 42 L101.6 53 L98.4 53 Z" fill={`url(#${ids.marble})`} />
      <path d="M68 64 C76 56 87 52 100 52 C113 52 124 56 132 64" fill="none" stroke={`url(#${ids.gold})`} strokeWidth="2.2" />
      {detail ? (
        <path d="M74 36 C82 30 92 28 100 28 C108 28 118 30 126 36" fill="none" stroke={`url(#${ids.gold})`} strokeWidth="1.2" />
      ) : null}
      {/* olive sprig at the left shoulder */}
      <path d="M36 190 C48 176 60 168 74 162" fill="none" stroke="#c6a86f" strokeWidth="1.6" />
      {[
        [44, 182, -40],
        [50, 175, 28],
        [57, 172, -48],
        [63, 167, 22],
        [70, 165, -36],
        [40, 187, 38],
      ].map(([x, y, r]) => (
        <ellipse key={`${x}-${y}`} cx={x} cy={y} rx="6" ry="2.3" fill={`url(#${ids.gold})`} transform={`rotate(${r} ${x} ${y})`} />
      ))}
      <circle cx="66" cy="172" r="2.2" fill={NAVY} />
    </g>
  );
}

/** Nora: loose waves bound by a navy ribbon, ringlets at the shoulders, a quill. */
function Nora(p: Part) {
  const { ids, detail } = p;
  const ringlet = (x: number, y: number, flip: number) =>
    `M${x} ${y} C${x + 7 * flip} ${y + 6} ${x - 5 * flip} ${y + 12} ${x + 3 * flip} ${y + 18} C${x + 9 * flip} ${y + 24} ${x - 3 * flip} ${y + 30} ${x + 2 * flip} ${y + 36}`;
  return (
    <g>
      {/* ringlets falling behind to the shoulders */}
      {[[74, 112, -1], [80, 116, 1], [126, 112, 1], [120, 116, -1]].map(([x, y, f]) => (
        <path
          key={`${x}`}
          d={ringlet(x, y, f)}
          fill="none"
          stroke={`url(#${ids.hair})`}
          strokeWidth="7"
          strokeLinecap="round"
        />
      ))}
      <Hair
        {...p}
        d="M70 96 C62 70 76 40 100 38 C124 40 138 70 130 96 C134 108 132 118 126 124 C122 110 120 96 120 84 C112 70 88 70 80 84 C80 96 78 110 74 124 C68 118 66 108 70 96 Z"
        grooves={[
          'M74 92 C70 76 76 58 88 50', 'M80 88 C78 74 84 62 94 56',
          'M126 92 C130 76 124 58 112 50', 'M120 88 C122 74 116 62 106 56',
          'M72 104 C76 110 74 116 76 122', 'M128 104 C124 110 126 116 124 122',
        ]}
      />
      <Drapery {...p} />
      <Neck {...p} />
      <Face {...p} smile={0.5} />
      {/* loose waves swept from a soft parting over the brow */}
      <Hair
        {...p}
        d="M72 84 C68 62 82 46 100 46 C118 46 132 62 128 84 C124 72 114 64 104 64 C108 60 110 58 112 56 C104 58 96 62 90 66 C82 68 76 74 72 84 Z"
        grooves={[
          'M76 76 C80 64 90 56 100 54', 'M80 80 C86 70 94 66 102 64',
          'M124 76 C120 64 110 56 102 52', 'M122 80 C118 72 112 68 106 66',
          'M88 60 C92 62 94 66 92 70',
        ]}
      />
      {/* the ribbon fillet, with its ends falling at the right */}
      <path d="M71 70 C82 54 118 54 129 70" fill="none" stroke={NAVY} strokeWidth="4" strokeLinecap="round" />
      <path d="M72 69 C83 54.5 117 54.5 128 69" fill="none" stroke={BEIGE} strokeWidth="0.7" opacity="0.7" />
      <path d="M129 70 C135 80 132 92 137 102" fill="none" stroke={NAVY} strokeWidth="2.6" strokeLinecap="round" />
      <path d="M130 71 C138 78 140 86 145 94" fill="none" stroke={NAVY} strokeWidth="2.2" strokeLinecap="round" />
      {/* the quill resting against the right shoulder */}
      <g transform="translate(-14 -8)">
        <path d="M128 200 C138 178 150 156 166 134" fill="none" stroke="#a88a55" strokeWidth="1.4" />
        <path
          d="M166 134 C160 148 150 162 140 178 C138 170 146 154 166 134 Z M166 134 C170 146 162 162 150 176 C152 164 158 148 166 134 Z"
          fill={BEIGE}
        />
        {detail ? (
          <g stroke="#bba985" strokeWidth="0.6">
            {[0, 1, 2, 3, 4, 5, 6].map((i) => (
              <path key={i} d={`M${163 - i * 3.4} ${139 + i * 5} l6 1.5 M${163 - i * 3.4} ${139 + i * 5} l-4 3`} />
            ))}
          </g>
        ) : null}
      </g>
    </g>
  );
}

/** Vera: centre-parted waves drawn into a low knot; a small balance at her side. */
function Vera(p: Part) {
  const { ids, detail } = p;
  return (
    <g>
      {/* the knot, low at the back, mostly behind the neck */}
      <ellipse cx="114" cy="134" rx="15" ry="10" fill={`url(#${ids.hair})`} />
      <ellipse cx="114" cy="134" rx="15" ry="10" fill={`url(#${ids.round})`} />
      <path d="M118 124 C121 130 121 138 118 144" fill="none" stroke={NAVY} strokeWidth="2.2" strokeLinecap="round" />
      {detail ? (
        <path d="M102 132 C108 126 120 126 128 132 M104 138 C110 142 120 141 127 136" fill="none" stroke={SHADOW} strokeWidth="1.1" opacity="0.45" />
      ) : null}
      <Drapery {...p} />
      <Neck {...p} />
      <Face {...p} smile={0.3} />
      <Hair
        {...p}
        d="M100 46 C85 46 71 55 70 73 C69 86 72 98 78 108 C79 95 81 82 87 72 C91 64 96 59 100 57 Z M100 46 C115 46 129 55 130 73 C131 86 128 98 122 108 C121 95 119 82 113 72 C109 64 104 59 100 57 Z"
        grooves={[
          'M98 50 C88 52 77 60 74 74', 'M98 54 C90 58 81 67 78 82', 'M96 58 C90 64 85 74 82 90',
          'M102 50 C112 52 123 60 126 74', 'M102 54 C110 58 119 67 122 82', 'M104 58 C110 64 115 74 118 90',
        ]}
      />
      <path d="M100 46 L100 57" stroke={SHADOW} strokeWidth="1.1" opacity="0.6" />
      {/* the balance, held level at her side */}
      <g transform="translate(58 126) scale(0.85)">
        <path d="M0 -8 L0 46" stroke={`url(#${ids.gold})`} strokeWidth="2.4" />
        <path d="M-22 0 L22 0" stroke={`url(#${ids.gold})`} strokeWidth="2.2" strokeLinecap="round" />
        <circle cy="-10" r="3" fill={`url(#${ids.gold})`} />
        <path d="M-22 0 L-29 20 M-22 0 L-15 20 M22 0 L15 20 M22 0 L29 20" stroke="#c6a86f" strokeWidth="0.9" />
        <path d="M-31 20 C-29 27 -15 27 -13 20 Z M13 20 C15 27 29 27 31 20 Z" fill={`url(#${ids.gold})`} />
        <path d="M-9 46 L9 46" stroke={`url(#${ids.gold})`} strokeWidth="3.2" strokeLinecap="round" />
      </g>
    </g>
  );
}

/** Cleo, muse of history: a laurel wreath on soft waves, a scroll held to the chest. */
function Cleo(p: Part) {
  const { ids } = p;
  const leaves = Array.from({ length: 9 }, (_, i) => i);
  return (
    <g>
      <Hair
        {...p}
        d="M70 72 C62 96 64 122 72 142 C78 146 84 144 86 138 C82 120 80 100 80 82 Z M130 72 C138 96 136 122 128 142 C122 146 116 144 114 138 C118 120 120 100 120 82 Z"
        grooves={['M70 92 C68 110 70 126 76 138', 'M76 88 C74 108 76 124 80 136', 'M130 92 C132 110 130 126 124 138', 'M124 88 C126 108 124 124 120 136']}
      />
      <Drapery {...p} />
      <Neck {...p} />
      <Face {...p} smile={0.2} />
      <Hair
        {...p}
        d="M71 84 C66 60 80 42 100 42 C120 42 134 60 129 84 C125 70 115 61 100 61 C85 61 75 70 71 84 Z"
        grooves={['M75 74 C80 60 91 53 100 52', 'M125 74 C120 60 109 53 100 52', 'M78 80 C84 68 92 63 100 63', 'M122 80 C116 68 108 63 100 63']}
      />
      {/* laurel wreath: two branches meeting at the brow */}
      {[-1, 1].map((side) =>
        leaves.map((i) => {
          const t = i / (leaves.length - 1);
          const angle = Math.PI * (0.98 - t * 0.46);
          const x = 100 - side * Math.cos(angle) * 31;
          const y = 66 - Math.sin(angle) * 22;
          const rot = side * (t * 70 - 20);
          return (
            <ellipse
              key={`${side}-${i}`}
              cx={x}
              cy={y}
              rx="5.6"
              ry="2.2"
              fill={`url(#${ids.gold})`}
              transform={`rotate(${rot} ${x} ${y})`}
            />
          );
        }),
      )}
      {/* the scroll, held across the chest */}
      <g transform="translate(100 170) rotate(-10) scale(0.9)">
        <rect x="-36" y="-10" width="72" height="20" rx="2" fill="#f2eadb" />
        <rect x="-36" y="2" width="72" height="8" fill="#d8ccb3" opacity="0.6" />
        <ellipse cx="-36" cy="0" rx="5.4" ry="10.4" fill={`url(#${ids.gold})`} />
        <ellipse cx="36" cy="0" rx="5.4" ry="10.4" fill={`url(#${ids.gold})`} />
        <ellipse cx="36" cy="0" rx="2.2" ry="4.4" fill="#a88a55" />
        <path d="M-26 -4 L24 -4 M-26 1 L18 1" stroke="#b8a582" strokeWidth="0.9" strokeLinecap="round" />
      </g>
    </g>
  );
}

const BUSTS: Record<GoddessId, (p: Part) => ReactNode> = {
  atrium: Juno,
  library: Athena,
  scriptorium: Nora,
  observatory: Vera,
  archive: Cleo,
};

interface GoddessProps {
  id: GoddessId;
  size?: number;
  className?: string;
  /** Leave out the navy disc and rim, to stand the bust on a page. */
  bare?: boolean;
}

/** One goddess as a marble bust on a navy disc with a beige rim. */
export function Goddess({ id, size = 96, className, bare = false }: GoddessProps) {
  const uid = useId().replace(/:/g, '');
  const ids: Ids = {
    marble: `gm-${uid}`,
    hair: `gh-${uid}`,
    round: `gr-${uid}`,
    ground: `gg-${uid}`,
    gold: `gd-${uid}`,
    clip: `gc-${uid}`,
    veil: `gv-${uid}`,
    glow: `gw-${uid}`,
    blur: `gb-${uid}`,
    blurSoft: `gbs-${uid}`,
  };
  const detail = size >= 48;
  const Bust = BUSTS[id];
  const bust = <Bust ids={ids} detail={detail} />;
  return (
    <svg
      viewBox="0 0 200 200"
      width={size}
      height={size}
      className={cn('shrink-0', className)}
      aria-hidden="true"
      focusable="false"
      overflow="visible"
    >
      <defs>
        <radialGradient id={ids.marble} cx="0.34" cy="0.26" r="0.9">
          <stop offset="0" stopColor="#fffdf8" />
          <stop offset="0.45" stopColor="#f1ede5" />
          <stop offset="1" stopColor="#c3c9d2" />
        </radialGradient>
        <radialGradient id={ids.hair} cx="0.32" cy="0.22" r="0.95">
          <stop offset="0" stopColor="#f8f4ec" />
          <stop offset="0.55" stopColor="#e2ded6" />
          <stop offset="1" stopColor="#adb5c1" />
        </radialGradient>
        {/* turns each flat shape into a rounded form, lit from the upper left */}
        <radialGradient id={ids.round} cx="0.36" cy="0.32" r="0.78">
          <stop offset="0.45" stopColor="#3c4b63" stopOpacity="0" />
          <stop offset="1" stopColor="#3c4b63" stopOpacity="0.38" />
        </radialGradient>
        <radialGradient id={ids.ground} cx="0.5" cy="0.32" r="0.78">
          <stop offset="0" stopColor="#21416f" />
          <stop offset="0.6" stopColor={NAVY} />
          <stop offset="1" stopColor={NAVY_DEEP} />
        </radialGradient>
        <linearGradient id={ids.gold} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#f6ecd3" />
          <stop offset="1" stopColor="#c4a56b" />
        </linearGradient>
        <linearGradient id={ids.veil} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f4f1ea" stopOpacity="0.9" />
          <stop offset="1" stopColor="#c9d0da" stopOpacity="0.4" />
        </linearGradient>
        <radialGradient id={ids.glow} cx="0.5" cy="0.45" r="0.5">
          <stop offset="0" stopColor="#4a74aa" stopOpacity="0.55" />
          <stop offset="1" stopColor="#4a74aa" stopOpacity="0" />
        </radialGradient>
        <filter id={ids.blur} x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="2.2" />
        </filter>
        <filter id={ids.blurSoft} x="-10%" y="-10%" width="120%" height="120%">
          <feGaussianBlur stdDeviation="0.7" />
        </filter>
        <clipPath id={ids.clip}>
          <circle cx="100" cy="100" r="99" />
        </clipPath>
      </defs>
      {bare ? (
        bust
      ) : (
        <>
          <g clipPath={`url(#${ids.clip})`}>
            <rect width="200" height="200" fill={`url(#${ids.ground})`} />
            <circle cx="100" cy="88" r="84" fill={`url(#${ids.glow})`} />
            {/* framed close, like a museum photograph of the bust */}
            <g transform="translate(100 104) scale(1.12) translate(-100 -96)">{bust}</g>
          </g>
          <circle cx="100" cy="100" r="98" fill="none" stroke={BEIGE} strokeWidth={detail ? 2.5 : 5} />
        </>
      )}
    </svg>
  );
}
