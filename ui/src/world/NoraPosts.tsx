// Nora's concepts as an Instagram profile: a compact grid of post tiles, and a
// post viewer that opens on click. Reels play through their shots like a video,
// carousels swipe, and like, save, share and comments all respond. No images
// exist, so every frame is composed in code from the concept's hook, caption,
// picture description and the customer phrases it reuses.

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlarmClock,
  Bookmark,
  Camera,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Columns2,
  DoorOpen,
  Footprints,
  GalleryHorizontal,
  Hand,
  Heart,
  Image as ImageIcon,
  Lamp,
  ListChecks,
  type LucideIcon,
  MessageCircle,
  Pause,
  Play,
  Plug,
  RotateCcw,
  Send,
  Shirt,
  Smartphone,
  Sparkles,
  Sun,
  Table2,
  Type,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { cn } from '../lib/cn';
import type { Concept, LanguagePhrase } from '../lib/api';

// ------------------------------------------------------------------ text

const FORMAT_LEAD =
  /^(?:single-take |clean editorial |static |split-screen )?(?:reel|carousel|static post|post)\s*(?:with|on|of|showing)?\s*/i;

/** Split the picture description into shots, and pull out its mood line. */
export function shotsOf(visual: string): { beats: string[]; mood: string | null; notes: string[] } {
  // Protect quoted on-screen words so their full stops do not split a shot.
  const quoted: string[] = [];
  const masked = visual.replace(/\s+/g, ' ').replace(/'[^']{2,120}'/g, (match) => {
    quoted.push(match);
    return `\u0000${quoted.length - 1}\u0000`;
  });
  const unmask = (text: string) => text.replace(/\u0000(\d+)\u0000/g, (_, i: string) => quoted[Number(i)]);
  let mood: string | null = null;
  const notes: string[] = [];
  let parts = masked
    .split(/(?<=[.;!?])\s+|:\s+|,\s+then\s+|\s+then\s+/i)
    .map((part) => part.replace(/[.;]+$/, '').trim())
    .filter((part) => {
      if (/^(the mood is|mood:)/i.test(part) || /^[a-z]+, [a-z]+(,| and) /i.test(part)) {
        mood = unmask(part.replace(/^(the mood is|mood:)\s*/i, ''));
        return false;
      }
      // Production rules ("figures must be verified") are notes, not shots.
      if (/\bmust\b|before publishing/i.test(part)) {
        notes.push(unmask(part));
        return false;
      }
      return true;
    })
    .map((part) => part.replace(FORMAT_LEAD, ''))
    .filter((part) => part.length >= 12);
  if (parts.length < 3) {
    const pieces = parts
      .flatMap((part) => part.split(/,\s+(?:and\s+)?|\s+while\s+/i))
      .filter((piece) => piece.length >= 12);
    if (pieces.length > parts.length) parts = pieces;
  }
  const beats = parts
    .slice(0, 5)
    .map((part) => unmask(part))
    .map((part) => part[0].toUpperCase() + part.slice(1));
  return { beats, mood, notes };
}

function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** Words the brief asked to show on screen, e.g. 'Warranty. Local repair.'. */
function quotedLabels(visual: string): string[] {
  return [...visual.matchAll(/'([^']{3,80})'/g)]
    .map((m) => m[1])
    .flatMap((q) => q.split(/[.,]\s*/))
    .map((q) => q.trim())
    .filter(Boolean)
    .slice(0, 4);
}

function handleOf(brand: string): string {
  return brand.toLowerCase().replace(/[^a-z0-9]+/g, '') || 'brand';
}

function initials(name: string | null): string {
  if (!name) return '?';
  return name
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
}

// A stable, believable placeholder like count per concept (not real data).
function seedCount(id: string): number {
  let hash = 0;
  for (const ch of id) hash = (hash * 31 + ch.charCodeAt(0)) | 0;
  return 140 + (Math.abs(hash) % 860);
}

const FORMAT_ICON: Record<string, LucideIcon> = {
  reel: Clapperboard,
  carousel: GalleryHorizontal,
};

const FORMAT_LABEL: Record<string, string> = {
  reel: 'Reel',
  carousel: 'Carousel',
};

function formatOf(concept: Concept): 'reel' | 'carousel' | 'single' {
  if (concept.format === 'reel') return 'reel';
  if (concept.format === 'carousel') return 'carousel';
  return 'single';
}

// --------------------------------------------------------------- surfaces

// Engraved-paper hatching used wherever a photograph would sit.
const HATCH =
  'bg-[repeating-linear-gradient(135deg,rgba(42,28,16,0.10)_0_1px,transparent_1px_7px),repeating-linear-gradient(45deg,rgba(42,28,16,0.05)_0_1px,transparent_1px_11px)]';

const SKETCHES: [RegExp, LucideIcon][] = [
  [/split|beside|side by side/i, Columns2],
  [/clock|timer|time-lapse|counter/i, AlarmClock],
  [/grid|spreadsheet|cells|figure|cfm|number/i, Table2],
  [/checklist|tick|boxes/i, ListChecks],
  [/quote|text|card|caption|type/i, Type],
  [/window|light|sun/i, Sun],
  [/vanity|lamp|desk/i, Lamp],
  [/phone|log|screen/i, Smartphone],
  [/cable|power|plug/i, Plug],
  [/outfit|dress/i, Shirt],
  [/door|walks|leaves/i, DoorOpen],
  [/\bwalk/i, Footprints],
  [/hand|style|attachment/i, Hand],
  [/curls|hair|finished|zoom/i, Sparkles],
];

function sketchFor(beat: string): LucideIcon {
  return SKETCHES.find(([pattern]) => pattern.test(beat))?.[1] ?? Camera;
}

function Avatar({ brand, size = 32 }: { brand: string; size?: number }) {
  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-full bg-ink-black font-display text-paper-white shadow-[0_0_0_2px_var(--color-paper-white),0_0_0_3.5px_var(--color-signal-blue)]"
      style={{ width: size, height: size, fontSize: size * 0.4 }}
      aria-hidden="true"
    >
      {brand.slice(0, 1).toUpperCase()}
    </span>
  );
}

// ----------------------------------------------------------------- tiles

/** A grid tile: the post's cover, as it would sit on the profile. */
// Three cover tones so a profile of drafts does not read as one block.
const TILE_TONES = [
  { cls: 'bg-[linear-gradient(160deg,#3b2616,#140d07)] text-paper-white', dark: true },
  { cls: 'bg-ink-black text-paper-white', dark: true },
  { cls: 'bg-ash-mist text-ink-black', dark: false },
];

function Tile({ concept, onOpen, position }: { concept: Concept; onOpen: () => void; position: number }) {
  const format = formatOf(concept);
  const Icon = FORMAT_ICON[concept.format] ?? ImageIcon;
  const tone =
    format === 'single'
      ? { cls: 'bg-paper-white text-ink-black', dark: false }
      : TILE_TONES[position % TILE_TONES.length];
  const dark = tone.dark;
  return (
    <button
      type="button"
      onClick={onOpen}
      data-post-tile
      aria-label={`Open ${FORMAT_LABEL[concept.format] ?? 'post'}: ${concept.hook}`}
      className={cn(
        'group relative aspect-square overflow-hidden text-left focus-visible:z-10',
        tone.cls,
      )}
    >
      <span className={cn('absolute inset-0', dark ? 'opacity-40' : 'opacity-70', HATCH)} />
      <span className="relative flex h-full flex-col justify-end p-4 md:p-5">
        <span
          className={cn(
            'font-display text-[15px] leading-[1.2] tracking-[0.02em] md:text-[20px]',
            format === 'single' && 'italic',
          )}
        >
          {concept.hook}
        </span>
      </span>
      <Icon
        size={18}
        className={cn('absolute top-3 right-3', dark ? 'text-paper-white' : 'text-ink-black')}
        aria-hidden="true"
      />
      <span
        className="absolute top-3 left-3 flex h-7 w-7 items-center justify-center rounded-full bg-paper-white/90 text-[11px] font-semibold text-ink-black"
        title={concept.persona_name ? `Made for ${concept.persona_name}` : undefined}
      >
        {initials(concept.persona_name)}
      </span>
      {/* Hover veil, as on a profile grid. */}
      <span className="absolute inset-0 flex items-center justify-center gap-5 bg-ink-black/55 text-[15px] font-semibold text-paper-white opacity-0 transition-opacity group-hover:opacity-100">
        <span className="flex items-center gap-1.5">
          <Heart size={18} fill="currentColor" /> {seedCount(concept.id)}
        </span>
        <span className="flex items-center gap-1.5">
          <MessageCircle size={18} fill="currentColor" /> {concept.phrase_ids.length}
        </span>
      </span>
    </button>
  );
}

interface PostGridProps {
  concepts: Concept[];
  brand: string;
  phrases: Map<string, LanguagePhrase>;
}

/** The profile header, persona filter chips, and the grid of posts. */
export function PostGrid({ concepts, brand, phrases }: PostGridProps) {
  const [persona, setPersona] = useState<string>('all');
  const [open, setOpen] = useState<number | null>(null);
  const people = useMemo(() => {
    const seen = new Map<string, string>();
    concepts.forEach((c) => {
      if (c.persona_name && !seen.has(c.persona_id)) seen.set(c.persona_id, c.persona_name);
    });
    return [...seen.entries()];
  }, [concepts]);
  const shown = persona === 'all' ? concepts : concepts.filter((c) => c.persona_id === persona);

  return (
    <div className="force-light flex flex-col gap-5">
      <header className="flex w-full max-w-[880px] flex-wrap items-center gap-5 rounded-[14px] bg-paper-white p-5 shadow-hairline">
        <Avatar brand={brand} size={64} />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-[20px] font-semibold text-ink-black">{handleOf(brand)}</span>
          <span className="text-[15px] text-graphite">
            <strong className="text-ink-black">{concepts.length}</strong> ideas ·{' '}
            <strong className="text-ink-black">{people.length}</strong>{' '}
            {people.length === 1 ? 'persona' : 'personas'}
          </span>
          <span className="text-[15px] italic text-smoke">
            Concepts drafted by Nora from your customers’ own words
          </span>
        </div>
      </header>

      {people.length > 1 ? (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by persona">
          {[['all', 'All'] as [string, string], ...people].map(([id, name]) => (
            <button
              key={id}
              type="button"
              aria-pressed={persona === id}
              onClick={() => setPersona(id)}
              className={cn(
                'rounded-full px-4 py-1.5 text-[14px] transition-colors',
                persona === id
                  ? 'bg-ink-black text-paper-white'
                  : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
              )}
            >
              {id === 'all' ? `All ${concepts.length}` : name.split(' ')[0]}
            </button>
          ))}
        </div>
      ) : null}

      <div className="grid w-full max-w-[880px] grid-cols-2 gap-1 overflow-hidden rounded-[18px] md:grid-cols-3">
        {shown.map((concept, position) => (
          <Tile
            key={concept.id}
            position={position}
            concept={concept}
            onOpen={() => setOpen(concepts.indexOf(concept))}
          />
        ))}
      </div>

      {open !== null && concepts[open] ? (
        <PostViewer
          concepts={concepts}
          index={open}
          onIndex={setOpen}
          onClose={() => setOpen(null)}
          brand={brand}
          phrases={phrases}
        />
      ) : null}
    </div>
  );
}

// ------------------------------------------------------------------- reel

const BEAT_MS = 3000;

interface ReelFrame {
  kind: 'hook' | 'beat';
  text: string;
  index: number;
}

/** A reel that plays its shots like a video: stories-style progress, tap to skip. */
function ReelPlayer({ concept, brand }: { concept: Concept; brand: string }) {
  const { beats } = useMemo(() => shotsOf(concept.visual), [concept.visual]);
  const frames: ReelFrame[] = useMemo(
    () => [
      { kind: 'hook', text: concept.hook, index: 0 },
      ...beats.map((text, i) => ({ kind: 'beat' as const, text, index: i + 1 })),
    ],
    [beats, concept.hook],
  );
  const [frame, setFrame] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [muted, setMuted] = useState(true);
  const ended = frame === frames.length - 1 && elapsed >= BEAT_MS;

  // The clock only counts; moving to the next shot happens in its own effect.
  useEffect(() => {
    if (!playing || ended) return undefined;
    let last = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      const step = now - last;
      last = now;
      setElapsed((value) => Math.min(BEAT_MS, value + step));
    }, 50);
    return () => window.clearInterval(timer);
  }, [playing, ended]);

  useEffect(() => {
    if (elapsed >= BEAT_MS && frame < frames.length - 1) {
      setFrame(frame + 1);
      setElapsed(0);
    }
  }, [elapsed, frame, frames.length]);

  const jump = (to: number) => {
    setFrame(Math.max(0, Math.min(frames.length - 1, to)));
    setElapsed(0);
    setPlaying(true);
  };
  const replay = () => jump(0);
  const current = frames[frame];
  const Icon = current.kind === 'beat' ? sketchFor(current.text) : Clapperboard;
  const lines = current.kind === 'hook' ? concept.hook.split(/(?<=[.?!])\s+/).filter(Boolean) : [];

  return (
    <div className="relative aspect-[9/16] max-h-[72vh] w-full overflow-hidden bg-[#120c07] text-paper-white select-none">
      {/* The frame: warm-lit hatched picture, its subject drawn in fine line. */}
      <div
        key={frame}
        className="room-enter absolute inset-0 bg-[radial-gradient(120%_70%_at_70%_20%,#8a5a32_0%,#3e2614_45%,#120c07_100%)]"
      >
        <div className={cn('absolute inset-0 opacity-70', HATCH)} />
        {current.kind === 'beat' ? (
          <div className="absolute inset-x-0 top-[22%] flex justify-center">
            <span className="flex h-28 w-28 items-center justify-center rounded-full border border-paper-white/40 bg-paper-white/10">
              <Icon size={56} strokeWidth={1} aria-hidden="true" />
            </span>
          </div>
        ) : null}
        <div className="absolute inset-x-0 bottom-0 h-1/2 bg-[linear-gradient(180deg,transparent,rgba(10,6,3,0.85))]" />
      </div>

      {/* Progress segments, one per shot. */}
      <div className="absolute inset-x-3 top-3 z-10 flex gap-1" aria-hidden="true">
        {frames.map((_, i) => (
          <span key={i} className="h-[3px] flex-1 overflow-hidden rounded-full bg-paper-white/30">
            <span
              className="block h-full bg-paper-white"
              style={{ width: i < frame ? '100%' : i === frame ? `${(elapsed / BEAT_MS) * 100}%` : '0%' }}
            />
          </span>
        ))}
      </div>
      <div className="absolute inset-x-3 top-6 z-10 flex items-center justify-between pt-1">
        <span className="flex items-center gap-2 text-[13px] font-semibold">
          <Avatar brand={brand} size={24} /> {handleOf(brand)}
        </span>
        <span className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            aria-label={playing ? 'Pause' : 'Play'}
            className="rounded-full p-1.5 hover:bg-paper-white/15"
          >
            {playing && !ended ? <Pause size={16} /> : <Play size={16} />}
          </button>
          <button
            type="button"
            onClick={() => setMuted((m) => !m)}
            aria-label={muted ? 'Unmute' : 'Mute'}
            title="Concept preview: no audio yet"
            className="rounded-full p-1.5 hover:bg-paper-white/15"
          >
            {muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
          </button>
        </span>
      </div>

      {/* Tap zones: left goes back a shot, right skips, middle pauses. */}
      <button
        type="button"
        aria-label="Previous shot"
        onClick={() => jump(frame - 1)}
        className="absolute top-16 bottom-28 left-0 z-[5] w-1/3"
      />
      <button
        type="button"
        aria-label={playing ? 'Pause' : 'Play'}
        onClick={() => (ended ? replay() : setPlaying((p) => !p))}
        className="absolute top-16 bottom-28 left-1/3 z-[5] w-1/3"
      />
      <button
        type="button"
        aria-label="Next shot"
        onClick={() => jump(frame + 1)}
        className="absolute top-16 right-0 bottom-28 z-[5] w-1/3"
      />

      {/* On-screen caption for the shot. */}
      <div className="pointer-events-none absolute inset-x-5 bottom-20 z-10 flex flex-col items-center gap-1.5 text-center">
        {current.kind === 'hook' ? (
          lines.map((line) => (
            <span
              key={line}
              className="rounded-[6px] bg-paper-white px-2.5 py-1 font-display text-[19px] leading-[1.25] text-ink-black"
            >
              {line}
            </span>
          ))
        ) : (
          <>
            <span className="text-[11px] tracking-[0.2em] text-paper-white/70 uppercase">
              Shot {current.index} of {beats.length}
            </span>
            <span className="rounded-[6px] bg-ink-black/70 px-3 py-1.5 text-[17px] leading-[1.3]">
              {current.text}
            </span>
          </>
        )}
      </div>

      {!playing && !ended ? (
        <span className="pointer-events-none absolute top-1/2 left-1/2 z-10 flex h-16 w-16 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-black/40 backdrop-blur-sm">
          <Play size={28} fill="currentColor" />
        </span>
      ) : null}
      {ended ? (
        <button
          type="button"
          onClick={replay}
          className="absolute top-1/2 left-1/2 z-20 flex -translate-x-1/2 -translate-y-1/2 items-center gap-2 rounded-full bg-paper-white px-5 py-2.5 text-[15px] font-semibold text-ink-black"
        >
          <RotateCcw size={16} /> Replay
        </button>
      ) : null}
      <span className="absolute bottom-3 left-4 z-10 font-mono text-[11px] text-paper-white/80">
        0:{String(Math.min(59, Math.round((frame * BEAT_MS + elapsed) / 1000))).padStart(2, '0')} / 0:
        {String(frames.length * 3).padStart(2, '0')}
      </span>
    </div>
  );
}

// --------------------------------------------------------------- carousel

interface SlideSpec {
  kind: 'hook' | 'quote' | 'point' | 'split' | 'cta';
  text: string;
  index?: number;
}

function slidesFor(concept: Concept, quotes: string[]): SlideSpec[] {
  const beats = shotsOf(concept.visual).beats.slice(0, 3);
  const caption = sentences(concept.caption);
  const slides: SlideSpec[] = [{ kind: 'hook', text: concept.hook }];
  if (quotes[0]) slides.push({ kind: 'quote', text: quotes[0] });
  beats.forEach((beat, i) => slides.push({ kind: i % 2 === 0 ? 'point' : 'split', text: beat, index: i + 1 }));
  slides.push({ kind: 'cta', text: caption[caption.length - 1] ?? concept.hook });
  return slides;
}

function Slide({ slide, brand }: { slide: SlideSpec; brand: string }) {
  if (slide.kind === 'hook') {
    return (
      <div className="relative flex h-full flex-col justify-between bg-[linear-gradient(160deg,#3b2616,#1c120a)] p-8 text-paper-white">
        <div className={cn('absolute inset-0 opacity-40', HATCH)} />
        <span className="relative text-[11px] tracking-[0.3em] text-paper-white/70 uppercase">{brand}</span>
        <p className="relative font-display text-[28px] leading-[1.2]">{slide.text}</p>
        <span className="relative flex items-center gap-1 text-[13px] text-paper-white/70">
          Swipe <ChevronRight size={13} />
        </span>
      </div>
    );
  }
  if (slide.kind === 'quote') {
    return (
      <div className="flex h-full flex-col justify-center gap-3 bg-ash-mist p-8">
        <span className="font-display text-[72px] leading-[0.6] text-signal-blue">“</span>
        <p className="text-[24px] italic leading-[1.25] text-ink-black">{slide.text}</p>
        <span className="text-[11px] tracking-[0.2em] text-smoke uppercase">A real customer review</span>
      </div>
    );
  }
  if (slide.kind === 'point') {
    return (
      <div className="relative flex h-full flex-col justify-end gap-3 bg-paper-white p-8">
        <span className="absolute top-3 left-7 font-display text-[120px] leading-none text-signal-blue/25">
          {slide.index}
        </span>
        <p className="relative text-[21px] leading-[1.3] text-ink-black">{slide.text}</p>
      </div>
    );
  }
  if (slide.kind === 'split') {
    return (
      <div className="grid h-full grid-cols-[38%_1fr] bg-paper-white">
        <div className={cn('flex items-end bg-ash-mist p-4', HATCH)}>
          <span className="font-display text-[48px] leading-none text-ink-black">{slide.index}</span>
        </div>
        <p className="self-center p-5 text-[19px] leading-[1.3] text-ink-black">{slide.text}</p>
      </div>
    );
  }
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 bg-ink-black p-8 text-center text-paper-white">
      <p className="font-display text-[22px] leading-[1.3]">{slide.text}</p>
      <span className="flex items-center gap-2 rounded-full bg-paper-white px-4 py-1.5 text-[13px] font-semibold text-ink-black">
        <Bookmark size={13} /> Save for later
      </span>
    </div>
  );
}

/** A swipeable carousel: drag or scroll, arrow buttons, dots. */
function Carousel({ slides, brand }: { slides: SlideSpec[]; brand: string }) {
  const track = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; left: number } | null>(null);
  const [active, setActive] = useState(0);
  const go = (index: number) => {
    const el = track.current;
    if (!el) return;
    const next = Math.max(0, Math.min(slides.length - 1, index));
    el.scrollTo({ left: next * el.clientWidth, behavior: 'smooth' });
    setActive(next);
  };
  return (
    <div className="relative" data-carousel>
      <div
        ref={track}
        onScroll={(event) => {
          const el = event.currentTarget;
          setActive(Math.round(el.scrollLeft / el.clientWidth));
        }}
        onPointerDown={(event) => {
          if (event.pointerType !== 'mouse' || !track.current) return;
          drag.current = { x: event.clientX, left: track.current.scrollLeft };
        }}
        onPointerMove={(event) => {
          if (!drag.current || !track.current) return;
          track.current.scrollLeft = drag.current.left - (event.clientX - drag.current.x);
        }}
        onPointerUp={(event) => {
          if (!drag.current || !track.current) return;
          const moved = event.clientX - drag.current.x;
          drag.current = null;
          go(active + (moved < -40 ? 1 : moved > 40 ? -1 : 0));
        }}
        onPointerLeave={() => {
          if (drag.current) {
            drag.current = null;
            go(active);
          }
        }}
        className="flex aspect-[4/5] max-h-[72vh] cursor-grab snap-x snap-mandatory overflow-x-auto [scrollbar-width:none] active:cursor-grabbing [&::-webkit-scrollbar]:hidden"
        data-lenis-prevent
      >
        {slides.map((slide, i) => (
          <div key={`${slide.kind}-${i}`} className="h-full w-full shrink-0 snap-center">
            <Slide slide={slide} brand={brand} />
          </div>
        ))}
      </div>
      <span className="absolute top-3 right-3 rounded-full bg-ink-black/70 px-2.5 py-0.5 text-[12px] text-paper-white">
        {active + 1}/{slides.length}
      </span>
      {active > 0 ? (
        <button
          type="button"
          aria-label="Previous slide"
          onClick={() => go(active - 1)}
          className="absolute top-1/2 left-3 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full bg-paper-white/90 text-ink-black shadow"
        >
          <ChevronLeft size={18} />
        </button>
      ) : null}
      {active < slides.length - 1 ? (
        <button
          type="button"
          aria-label="Next slide"
          data-next-slide
          onClick={() => go(active + 1)}
          className="absolute top-1/2 right-3 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full bg-paper-white/90 text-ink-black shadow"
        >
          <ChevronRight size={18} />
        </button>
      ) : null}
      <div
        className="absolute bottom-3 left-1/2 flex -translate-x-1/2 gap-1.5 rounded-full bg-ink-black/45 px-2 py-1"
        aria-hidden="true"
      >
        {slides.map((_, i) => (
          <span
            key={i}
            className={cn('h-1.5 w-1.5 rounded-full', i === active ? 'bg-paper-white' : 'bg-paper-white/40')}
          />
        ))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------ single post

function SinglePost({ concept, quotes }: { concept: Concept; quotes: string[] }) {
  const checks = quotedLabels(concept.visual);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  return (
    <div className="flex aspect-square max-h-[72vh] flex-col justify-center gap-4 bg-paper-white p-8">
      <span className="font-display text-[48px] leading-[0.6] text-signal-blue">“</span>
      <p className="text-[23px] italic leading-[1.25] text-ink-black">{quotes[0] ?? concept.hook}</p>
      {checks.length > 0 ? (
        <ul className="flex flex-col gap-1.5">
          {checks.map((check) => (
            <li key={check}>
              <button
                type="button"
                onClick={() =>
                  setTicked((prev) => {
                    const next = new Set(prev);
                    if (next.has(check)) next.delete(check);
                    else next.add(check);
                    return next;
                  })
                }
                className="flex items-center gap-2 text-[16px] text-ink-black"
              >
                <span
                  className={cn(
                    'flex h-4 w-4 items-center justify-center rounded-[3px] border-[1.5px] border-ink-black text-[11px]',
                    ticked.has(check) && 'bg-ink-black text-paper-white',
                  )}
                  aria-hidden="true"
                >
                  {ticked.has(check) ? '✓' : ''}
                </span>
                {check}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

// ----------------------------------------------------------------- viewer

interface PostViewerProps {
  concepts: Concept[];
  index: number;
  onIndex: (index: number) => void;
  onClose: () => void;
  brand: string;
  phrases: Map<string, LanguagePhrase>;
}

/** One post at a time, as Instagram shows it: header, media, actions, caption. */
function PostViewer({ concepts, index, onIndex, onClose, brand, phrases }: PostViewerProps) {
  const navigate = useNavigate();
  const dialog = useRef<HTMLDivElement>(null);
  const concept = concepts[index];
  const used = concept.phrase_ids.map((id) => phrases.get(id)).filter(Boolean) as LanguagePhrase[];
  const quotes = used.map((p) => p.text);
  const format = formatOf(concept);
  const { beats, mood, notes } = useMemo(() => shotsOf(concept.visual), [concept.visual]);

  const [liked, setLiked] = useState(false);
  const [bump, setBump] = useState(0);
  const [saved, setSaved] = useState(false);
  const [comments, setComments] = useState(false);
  const [more, setMore] = useState(false);
  const [shots, setShots] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  // Each post starts fresh.
  useEffect(() => {
    setLiked(false);
    setSaved(false);
    setComments(false);
    setMore(false);
    setShots(false);
  }, [concept.id]);

  const prev = useCallback(() => onIndex((index - 1 + concepts.length) % concepts.length), [concepts.length, index, onIndex]);
  const next = useCallback(() => onIndex((index + 1) % concepts.length), [concepts.length, index, onIndex]);

  // Esc closes, arrows move between posts, Tab stays inside the dialog.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    dialog.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'ArrowRight' && !(event.target as HTMLElement).closest('[data-carousel]')) next();
      if (event.key === 'ArrowLeft' && !(event.target as HTMLElement).closest('[data-carousel]')) prev();
      if (event.key === 'Tab' && dialog.current) {
        const items = [...dialog.current.querySelectorAll<HTMLElement>('button, a[href], [tabindex]:not([tabindex="-1"])')];
        if (!items.length) return;
        const first = items[0];
        const last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    const { overflow } = document.documentElement.style;
    document.documentElement.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.documentElement.style.overflow = overflow;
      opener?.focus?.();
    };
  }, [next, onClose, prev]);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), 1800);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const likes = seedCount(concept.id) + (liked ? 1 : 0);
  const share = async () => {
    const text = `${concept.hook}\n\n${concept.caption}`;
    try {
      await navigator.clipboard.writeText(text);
      setToast('Copied hook and caption');
    } catch {
      setToast('Copy did not work in this browser');
    }
  };
  const testWithVera = () => {
    onClose();
    navigate(`/vera?variant=${encodeURIComponent(concept.hook)}`);
  };

  let media: ReactNode;
  if (format === 'reel') media = <ReelPlayer key={concept.id} concept={concept} brand={brand} />;
  else if (format === 'carousel') media = <Carousel key={concept.id} slides={slidesFor(concept, quotes)} brand={brand} />;
  else media = <SinglePost key={concept.id} concept={concept} quotes={quotes} />;

  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-[rgba(18,12,7,0.78)] p-3 backdrop-blur-sm md:p-8"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      data-lenis-prevent
    >
      <button
        type="button"
        onClick={prev}
        aria-label="Previous idea"
        className="absolute left-3 hidden h-11 w-11 items-center justify-center rounded-full bg-paper-white/90 text-ink-black md:flex"
      >
        <ChevronLeft size={22} />
      </button>
      <button
        type="button"
        onClick={next}
        aria-label="Next idea"
        className="absolute right-3 hidden h-11 w-11 items-center justify-center rounded-full bg-paper-white/90 text-ink-black md:flex"
      >
        <ChevronRight size={22} />
      </button>

      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-label={`${FORMAT_LABEL[concept.format] ?? 'Post'}: ${concept.hook}`}
        data-post-viewer
        className="force-light flex max-h-full w-full max-w-[920px] flex-col overflow-hidden rounded-[18px] bg-paper-white shadow-2xl md:flex-row"
      >
        <div className={cn('flex items-center justify-center bg-ink-black md:w-[56%]', format === 'reel' && 'md:w-[46%]')}>
          <div className="w-full">{media}</div>
        </div>

        <div className="flex min-h-0 flex-1 flex-col">
          <div className="flex items-center gap-3 border-b border-ink-black/10 px-4 py-3">
            <Avatar brand={brand} size={32} />
            <div className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="text-[15px] font-semibold text-ink-black">{handleOf(brand)}</span>
              <span className="text-[13px] text-smoke">
                {FORMAT_LABEL[concept.format] ?? 'Post'} · concept, not yet posted
              </span>
            </div>
            <button
              type="button"
              onClick={onClose}
              data-autofocus
              aria-label="Close"
              className="rounded-full p-2 text-ink-black hover:bg-ash-mist"
            >
              <X size={20} />
            </button>
          </div>

          <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 py-3" data-lenis-prevent>
            {comments ? (
              <div className="flex flex-col gap-3">
                <span className="text-[12px] tracking-[0.16em] text-smoke uppercase">
                  Customer words this post reuses
                </span>
                {used.length ? (
                  used.map((p) => (
                    <div key={p.id} className="flex gap-2.5">
                      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-ash-mist text-[11px] text-smoke">
                        <MessageCircle size={13} />
                      </span>
                      <p className="text-[15px] leading-[1.35] text-ink-black">
                        <span className="font-semibold">real review</span> “{p.text}”
                        <span className="block text-[12px] text-smoke">
                          {p.sentiment} · from {p.evidence_id}
                        </span>
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-[15px] italic text-smoke">This idea does not quote a customer directly.</p>
                )}
              </div>
            ) : (
              <>
                <p className="text-[16px] leading-[1.45] text-ink-black">
                  <span className="font-semibold">{handleOf(brand)}</span>{' '}
                  <span className={cn(!more && 'line-clamp-3')}>{concept.caption}</span>
                </p>
                {!more && concept.caption.length > 140 ? (
                  <button type="button" onClick={() => setMore(true)} className="self-start text-[14px] text-smoke hover:text-ink-black">
                    more
                  </button>
                ) : null}
                {concept.persona_name ? (
                  <Link to={`/personas/${concept.persona_id}`} onClick={onClose} className="text-[15px] text-signal-blue hover:underline">
                    Made for {concept.persona_name}
                  </Link>
                ) : null}
                {mood ? <span className="text-[14px] italic text-smoke">Mood: {mood}</span> : null}
                {format === 'reel' && beats.length ? (
                  <div className="rounded-[12px] border border-ink-black/10">
                    <button
                      type="button"
                      onClick={() => setShots((s) => !s)}
                      aria-expanded={shots}
                      className="flex w-full items-center justify-between px-3 py-2.5 text-[14px] font-semibold text-ink-black"
                    >
                      Shot list ({beats.length})
                      <ChevronDown size={16} className={cn('transition-transform', shots && 'rotate-180')} />
                    </button>
                    {shots ? (
                      <ol className="flex flex-col gap-2 px-3 pb-3">
                        {beats.map((beat, i) => {
                          const Icon = sketchFor(beat);
                          return (
                            <li key={beat} className="flex gap-2.5 text-[14px] leading-[1.35] text-graphite">
                              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ash-mist">
                                <Icon size={13} aria-hidden="true" />
                              </span>
                              <span>
                                <span className="font-mono text-[11px] text-smoke">
                                  0:{String(i * 3 + 3).padStart(2, '0')}
                                </span>{' '}
                                {beat}
                              </span>
                            </li>
                          );
                        })}
                        {notes.map((note) => (
                          <li key={note} className="text-[13px] italic text-smoke">
                            Before posting: {note}
                          </li>
                        ))}
                      </ol>
                    ) : null}
                  </div>
                ) : null}
              </>
            )}
          </div>

          <div className="flex flex-col gap-2 border-t border-ink-black/10 px-4 py-3">
            <div className="flex items-center gap-4 text-ink-black">
              <button
                type="button"
                onClick={() => {
                  setLiked((l) => !l);
                  setBump((b) => b + 1);
                }}
                aria-pressed={liked}
                aria-label={liked ? 'Unlike' : 'Like'}
                className="transition-transform active:scale-90"
              >
                <Heart
                  key={bump}
                  size={24}
                  className={cn(liked && 'animate-[like-pop_350ms_ease-out] text-[#c0392b]')}
                  fill={liked ? 'currentColor' : 'none'}
                />
              </button>
              <button
                type="button"
                onClick={() => setComments((c) => !c)}
                aria-pressed={comments}
                aria-label="Comments"
              >
                <MessageCircle size={24} fill={comments ? 'currentColor' : 'none'} />
              </button>
              <button type="button" onClick={() => void share()} aria-label="Share: copy hook and caption">
                <Send size={23} />
              </button>
              <button
                type="button"
                onClick={() => setSaved((s) => !s)}
                aria-pressed={saved}
                aria-label={saved ? 'Unsave' : 'Save'}
                className="ml-auto"
              >
                <Bookmark size={24} fill={saved ? 'currentColor' : 'none'} />
              </button>
            </div>
            <span className="text-[15px] font-semibold text-ink-black">
              {likes.toLocaleString()} likes <span className="font-normal text-smoke">(preview)</span>
            </span>
            <button
              type="button"
              onClick={testWithVera}
              className="mt-1 self-start rounded-full bg-ink-black px-4 py-2 text-[13px] font-semibold text-paper-white hover:opacity-90"
            >
              Test this hook with Vera
            </button>
            <span className="text-[12px] text-smoke">
              {index + 1} of {concepts.length} · use ← → to browse
            </span>
          </div>
        </div>
      </div>

      {toast ? (
        <div role="status" className="absolute bottom-6 left-1/2 -translate-x-1/2 rounded-full bg-paper-white px-4 py-2 text-[14px] text-ink-black shadow-lg">
          {toast}
        </div>
      ) : null}
      <style>{'@keyframes like-pop{0%{transform:scale(1)}40%{transform:scale(1.35)}100%{transform:scale(1)}}'}</style>
    </div>,
    document.body,
  );
}
