// Nora's concepts drawn as the posts they would become: a phone showing the
// Reel cover, the swipeable carousel or the single post, plus a storyboard of
// the shots. No images exist, so every visual is composed in code from the
// concept's hook, caption, picture description and the customer phrases.

import { useRef, useState, type ReactNode } from 'react';
import {
  AlarmClock,
  BatteryFull,
  Camera,
  Columns2,
  DoorOpen,
  Footprints,
  Hand,
  Lamp,
  ListChecks,
  type LucideIcon,
  Plug,
  Shirt,
  Smartphone,
  Sparkles,
  Sun,
  Table2,
  Type,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Heart,
  MessageCircle,
  MoreHorizontal,
  Music2,
  Play,
  Send,
  Signal,
  Wifi,
} from 'lucide-react';
import { cn } from '../lib/cn';
import type { Concept, LanguagePhrase } from '../lib/api';

// ------------------------------------------------------------------ text

const FORMAT_LEAD =
  /^(?:single-take |clean editorial |static |split-screen )?(?:reel|carousel|static post|post)\s*(?:with|on|of|showing)?\s*/i;

/** Split the picture description into shots, and pull out its mood line. */
export function shotsOf(visual: string): {
  beats: string[];
  mood: string | null;
  notes: string[];
} {
  // Protect quoted on-screen words so their full stops do not split a shot.
  const quoted: string[] = [];
  const masked = visual.replace(/\s+/g, ' ').replace(/'[^']{2,120}'/g, (match) => {
    quoted.push(match);
    return `\u0000${quoted.length - 1}\u0000`;
  });
  const unmask = (text: string) =>
    text.replace(/\u0000(\d+)\u0000/g, (_, i: string) => quoted[Number(i)]);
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
  // Too few shots: break long sentences on commas and "while" (quotes are
  // still masked, so on-screen words stay whole).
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

/** Just the shots, for slides. */
export function beatsOf(visual: string): string[] {
  return shotsOf(visual).beats;
}

function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** Words the brief asked to show on screen, e.g. 'Warranty. Local repair.'. */
function quotedLabels(visual: string): string[] {
  const quoted = [...visual.matchAll(/'([^']{3,80})'/g)].map((m) => m[1]);
  return quoted
    .flatMap((q) => q.split(/[.,]\s*/))
    .map((q) => q.trim())
    .filter(Boolean)
    .slice(0, 4);
}

function timecode(seconds: number): string {
  return `0:${String(Math.round(seconds)).padStart(2, '0')}`;
}

// --------------------------------------------------------------- surfaces

// Engraved-paper hatching used wherever a photograph would sit.
const HATCH =
  'bg-[repeating-linear-gradient(135deg,rgba(42,28,16,0.10)_0_1px,transparent_1px_7px),repeating-linear-gradient(45deg,rgba(42,28,16,0.05)_0_1px,transparent_1px_11px)]';

function StatusBar({ dark }: { dark?: boolean }) {
  return (
    <div
      className={cn(
        'flex items-center justify-between px-6 pt-3 pb-1 text-[12px] font-semibold',
        dark ? 'text-paper-white' : 'text-ink-black',
      )}
    >
      <span>9:41</span>
      <span className="flex items-center gap-1">
        <Signal size={12} strokeWidth={2.4} />
        <Wifi size={12} strokeWidth={2.4} />
        <BatteryFull size={15} strokeWidth={2} />
      </span>
    </div>
  );
}

/** A modern phone: walnut bezel, island, rounded screen. */
function Phone({ children, dark }: { children: ReactNode; dark?: boolean }) {
  return (
    <div className="relative mx-auto w-[300px] shrink-0 rounded-[46px] bg-[linear-gradient(160deg,#4a3220,#1c120a)] p-[9px] shadow-[0_0_0_1px_#c9a25c,0_30px_60px_-24px_rgba(42,28,16,0.55)]">
      <div
        className={cn(
          'relative flex h-[610px] flex-col overflow-hidden rounded-[38px]',
          dark ? 'bg-[#120c07]' : 'bg-paper-white',
        )}
      >
        <span
          className="absolute top-2.5 left-1/2 z-20 h-[22px] w-[86px] -translate-x-1/2 rounded-full bg-black"
          aria-hidden="true"
        />
        {children}
      </div>
    </div>
  );
}

function Avatar({ brand, size = 30 }: { brand: string; size?: number }) {
  return (
    <span
      className="bg-dusk-mark inline-flex shrink-0 items-center justify-center rounded-full font-display text-[11px] text-ink-black shadow-[0_0_0_1.5px_#fffaf0,0_0_0_3px_#c9a25c]"
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {brand.slice(0, 1).toUpperCase()}
    </span>
  );
}

function handleOf(brand: string): string {
  return brand.toLowerCase().replace(/[^a-z0-9]+/g, '') || 'brand';
}

// ------------------------------------------------------------------- reel

function ReelPhone({ concept, brand }: { concept: Concept; brand: string }) {
  const lines = concept.hook.split(/(?<=[.?!])\s+/).filter(Boolean);
  return (
    <Phone dark>
      {/* The cover: a hatched, warm-lit frame with on-screen captions. */}
      <div
        className={cn(
          'absolute inset-0 bg-[radial-gradient(120%_70%_at_70%_20%,#a0683a_0%,#4a2e18_45%,#120c07_100%)]',
        )}
      >
        <div className={cn('absolute inset-0 opacity-70', HATCH)} />
        <div className="absolute inset-x-0 bottom-0 h-1/2 bg-[linear-gradient(180deg,transparent,rgba(10,6,3,0.85))]" />
      </div>
      <div className="relative z-10">
        <StatusBar dark />
        <div className="flex items-center justify-between px-4 pt-1 text-paper-white">
          <span className="font-display text-[15px] tracking-[0.06em]">Reels</span>
          <span className="text-[12px] opacity-80">Cover</span>
        </div>
        <div className="mx-4 mt-2 flex gap-1" aria-hidden="true">
          <span className="h-[3px] flex-1 overflow-hidden rounded-full bg-paper-white/30">
            <span className="block h-full w-1/3 bg-paper-white" />
          </span>
        </div>
      </div>
      <div className="relative z-10 flex flex-1 flex-col items-center justify-center gap-2 px-6 text-center">
        {lines.map((line) => (
          <span
            key={line}
            className="box-decoration-clone rounded-[6px] bg-paper-white px-2.5 py-1 font-display text-[19px] leading-[1.25] tracking-[0.02em] text-ink-black"
          >
            {line}
          </span>
        ))}
        <span className="mt-6 flex h-14 w-14 items-center justify-center rounded-full bg-black/35 text-paper-white backdrop-blur-sm">
          <Play size={24} fill="currentColor" />
        </span>
      </div>
      {/* Right-hand action rail. */}
      <div className="absolute right-3 bottom-28 z-10 flex flex-col items-center gap-4 text-paper-white">
        {[Heart, MessageCircle, Send, MoreHorizontal].map((Icon, i) => (
          <span key={i} className="flex flex-col items-center gap-0.5 text-[11px]">
            <Icon size={24} strokeWidth={1.8} />
          </span>
        ))}
      </div>
      <div className="relative z-10 flex flex-col gap-2 px-4 pb-6 text-paper-white">
        <div className="flex items-center gap-2">
          <Avatar brand={brand} size={28} />
          <span className="text-[14px] font-semibold">{handleOf(brand)}</span>
          <span className="rounded-[6px] border border-paper-white/70 px-2 py-0.5 text-[11px]">
            Follow
          </span>
        </div>
        <p className="line-clamp-2 pr-10 text-[14px] leading-[1.3]">{concept.caption}</p>
        <span className="flex items-center gap-1.5 text-[12px] opacity-85">
          <Music2 size={12} /> Original audio · {handleOf(brand)}
        </span>
      </div>
    </Phone>
  );
}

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

function Storyboard({ beats, seconds = 15 }: { beats: string[]; seconds?: number }) {
  const span = seconds / Math.max(1, beats.length);
  return (
    <ol
      className={cn(
        'grid grid-cols-2 gap-3',
        beats.length === 4 ? 'sm:grid-cols-4' : 'sm:grid-cols-3',
      )}
    >
      {beats.map((beat, i) => (
        <li
          key={beat}
          className="flex flex-col overflow-hidden rounded-[10px] bg-paper-white shadow-hairline"
        >
          <div className={cn('relative flex aspect-[4/5] items-center justify-center bg-[#efe3cb]', HATCH)}>
            <span className="absolute top-2 left-2 flex h-6 w-6 items-center justify-center rounded-full bg-ink-black font-display text-[11px] text-paper-white">
              {i + 1}
            </span>
            <span className="absolute right-2 bottom-2 rounded-[4px] bg-ink-black/80 px-1.5 py-0.5 font-mono text-[10px] text-paper-white">
              {timecode(i * span)}–{timecode((i + 1) * span)}
            </span>
            <Sketch beat={beat} />
          </div>
          <p className="px-3 py-2.5 text-[14px] leading-[1.3] text-graphite">{beat}</p>
        </li>
      ))}
    </ol>
  );
}

/** A thumbnail drawing of the shot: its subject in fine ink on hatched paper. */
function Sketch({ beat }: { beat: string }) {
  const Icon = sketchFor(beat);
  return (
    <span className="flex h-16 w-16 items-center justify-center rounded-full bg-paper-white/70 shadow-[0_0_0_1px_rgba(42,28,16,0.25)]">
      <Icon size={34} strokeWidth={1.1} color="#2a1c10" aria-hidden="true" />
    </span>
  );
}

// --------------------------------------------------------------- carousel

interface SlideSpec {
  kind: 'hook' | 'quote' | 'point' | 'split' | 'cta';
  text: string;
  index?: number;
}

function slidesFor(concept: Concept, quotes: string[]): SlideSpec[] {
  const beats = beatsOf(concept.visual).slice(0, 3);
  const caption = sentences(concept.caption);
  const slides: SlideSpec[] = [{ kind: 'hook', text: concept.hook }];
  if (quotes[0]) slides.push({ kind: 'quote', text: quotes[0] });
  beats.forEach((beat, i) =>
    slides.push({ kind: i % 2 === 0 ? 'point' : 'split', text: beat, index: i + 1 }),
  );
  slides.push({ kind: 'cta', text: caption[caption.length - 1] ?? concept.hook });
  return slides;
}

function Slide({ slide, brand, total, position }: { slide: SlideSpec; brand: string; total: number; position: number }) {
  const counter = (
    <span className="absolute top-3 right-3 rounded-full bg-ink-black/70 px-2 py-0.5 text-[11px] text-paper-white">
      {position}/{total}
    </span>
  );
  if (slide.kind === 'hook') {
    return (
      <div className="relative flex h-full flex-col justify-between bg-[linear-gradient(160deg,#3b2616,#1c120a)] p-6 text-paper-white">
        <div className={cn('absolute inset-0 opacity-40', HATCH)} />
        <span className="relative font-display text-[10px] tracking-[0.3em] text-gilt-soft uppercase">
          {brand}
        </span>
        <p className="relative font-display text-[24px] leading-[1.2] tracking-[0.02em]">{slide.text}</p>
        <span className="relative flex items-center gap-1 text-[12px] text-gilt-soft">
          Swipe <ChevronRight size={12} />
        </span>
        {counter}
      </div>
    );
  }
  if (slide.kind === 'quote') {
    return (
      <div className="relative flex h-full flex-col justify-center gap-3 bg-ash-mist p-7">
        <span className="font-display text-[64px] leading-[0.6] text-gilt">“</span>
        <p className="text-[22px] italic leading-[1.25] text-ink-black">{slide.text}</p>
        <span className="font-display text-[10px] tracking-[0.2em] text-smoke uppercase">
          A real customer review
        </span>
        {counter}
      </div>
    );
  }
  if (slide.kind === 'point') {
    return (
      <div className="relative flex h-full flex-col justify-end gap-3 bg-paper-white p-6">
        <span className="absolute top-2 left-5 font-display text-[110px] leading-none text-gilt/35">
          {slide.index}
        </span>
        <div className="gilt-rule w-12" />
        <p className="relative text-[19px] leading-[1.3] text-ink-black">{slide.text}</p>
        {counter}
      </div>
    );
  }
  if (slide.kind === 'split') {
    return (
      <div className="relative grid h-full grid-cols-[38%_1fr] bg-paper-white">
        <div className={cn('flex items-end bg-[#efe3cb] p-3', HATCH)}>
          <span className="font-display text-[44px] leading-none text-ink-black">{slide.index}</span>
        </div>
        <p className="self-center p-4 text-[17px] leading-[1.3] text-ink-black">{slide.text}</p>
        {counter}
      </div>
    );
  }
  return (
    <div className="relative flex h-full flex-col items-center justify-center gap-4 bg-[linear-gradient(180deg,#a8742a,#7f5010)] p-7 text-center text-paper-white">
      <p className="font-display text-[19px] leading-[1.3] tracking-[0.02em]">{slide.text}</p>
      <span className="flex items-center gap-2 rounded-full bg-paper-white px-4 py-1.5 text-[12px] font-semibold text-ink-black">
        <Bookmark size={12} /> Save for later
      </span>
      {counter}
    </div>
  );
}

function Carousel({ slides, brand }: { slides: SlideSpec[]; brand: string }) {
  const track = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  const go = (index: number) => {
    const el = track.current;
    if (!el) return;
    const next = Math.max(0, Math.min(slides.length - 1, index));
    el.scrollTo({ left: next * el.clientWidth, behavior: 'smooth' });
  };
  return (
    <div className="relative">
      <div
        ref={track}
        onScroll={(event) => {
          const el = event.currentTarget;
          setActive(Math.round(el.scrollLeft / el.clientWidth));
        }}
        className="flex aspect-[4/5] snap-x snap-mandatory overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        data-lenis-prevent
      >
        {slides.map((slide, i) => (
          <div key={`${slide.kind}-${i}`} className="h-full w-full shrink-0 snap-center">
            <Slide slide={slide} brand={brand} total={slides.length} position={i + 1} />
          </div>
        ))}
      </div>
      {active > 0 ? (
        <button
          type="button"
          aria-label="Previous slide"
          onClick={() => go(active - 1)}
          className="absolute top-1/2 left-2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full bg-paper-white/90 text-ink-black shadow"
        >
          <ChevronLeft size={16} />
        </button>
      ) : null}
      {active < slides.length - 1 ? (
        <button
          type="button"
          aria-label="Next slide"
          onClick={() => go(active + 1)}
          className="absolute top-1/2 right-2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full bg-paper-white/90 text-ink-black shadow"
        >
          <ChevronRight size={16} />
        </button>
      ) : null}
      <Dots count={slides.length} active={active} />
    </div>
  );
}

function Dots({ count, active }: { count: number; active: number }) {
  return (
    <div className="absolute -bottom-6 left-1/2 flex -translate-x-1/2 gap-1" aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <span
          key={i}
          className={cn('h-1.5 w-1.5 rounded-full', i === active ? 'bg-signal-blue' : 'bg-smoke/35')}
        />
      ))}
    </div>
  );
}

// ------------------------------------------------------------ single post

function SinglePost({ concept, quotes }: { concept: Concept; quotes: string[] }) {
  const checks = quotedLabels(concept.visual);
  return (
    <div className="flex aspect-square flex-col justify-center gap-4 bg-paper-white p-7">
      <span className="font-display text-[44px] leading-[0.6] text-gilt">“</span>
      <p className="text-[21px] italic leading-[1.25] text-ink-black">{quotes[0] ?? concept.hook}</p>
      {checks.length > 0 ? (
        <ul className="flex flex-col gap-1.5">
          {checks.map((check) => (
            <li key={check} className="flex items-center gap-2 text-[15px] text-ink-black">
              <span className="h-4 w-4 rounded-[3px] border-[1.5px] border-ink-black" aria-hidden="true" />
              {check}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

// -------------------------------------------------------------- feed post

function FeedPhone({ concept, brand, quotes }: { concept: Concept; brand: string; quotes: string[] }) {
  const [expanded, setExpanded] = useState(false);
  const carousel = concept.format === 'carousel';
  return (
    <Phone>
      <StatusBar />
      <div className="flex items-center justify-between px-4 pt-1 pb-2">
        <span className="font-display text-[17px] tracking-[0.04em] text-ink-black">Instagram</span>
        <span className="flex gap-3 text-ink-black">
          <Heart size={18} />
          <Send size={18} />
        </span>
      </div>
      <div className="flex items-center gap-2 px-3 py-2">
        <Avatar brand={brand} />
        <div className="flex flex-col leading-tight">
          <span className="text-[13px] font-semibold text-ink-black">{handleOf(brand)}</span>
          <span className="text-[11px] text-smoke">Sponsored</span>
        </div>
        <MoreHorizontal size={16} className="ml-auto text-ink-black" />
      </div>
      {carousel ? (
        <Carousel slides={slidesFor(concept, quotes)} brand={brand} />
      ) : (
        <SinglePost concept={concept} quotes={quotes} />
      )}
      <div className={cn('flex items-center gap-3.5 px-3 text-ink-black', carousel ? 'pt-3' : 'pt-2.5')}>
        <Heart size={21} strokeWidth={1.8} />
        <MessageCircle size={21} strokeWidth={1.8} />
        <Send size={21} strokeWidth={1.8} />
        <Bookmark size={21} strokeWidth={1.8} className="ml-auto" />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 pt-1.5 pb-4 text-[13.5px] leading-[1.35] text-ink-black" data-lenis-prevent>
        <span className="font-semibold">{handleOf(brand)}</span>{' '}
        <span className={expanded ? '' : 'line-clamp-2'}>{concept.caption}</span>
        {!expanded ? (
          <button type="button" onClick={() => setExpanded(true)} className="text-smoke">
            more
          </button>
        ) : null}
        <p className="mt-2 text-[12.5px] text-smoke">View comments</p>
        <p className="mt-1 text-[10px] tracking-[0.08em] text-smoke uppercase">
          Concept · not yet posted
        </p>
      </div>
    </Phone>
  );
}

// ------------------------------------------------------------------ card

const FORMAT_LABEL: Record<string, string> = {
  reel: 'Reel · about 15 seconds',
  carousel: 'Carousel',
  static: 'Single post',
};

interface ConceptMockupProps {
  concept: Concept;
  brand: string;
  phrases: Map<string, LanguagePhrase>;
  /** Link to the persona the concept was written for. */
  personaLink: ReactNode;
}

/** One concept as a finished-looking post with its storyboard and sources. */
export function ConceptMockup({ concept, brand, phrases, personaLink }: ConceptMockupProps) {
  const used = concept.phrase_ids
    .map((id) => phrases.get(id))
    .filter((p): p is LanguagePhrase => Boolean(p));
  const quotes = used.map((p) => p.text);
  const { beats, mood, notes } = shotsOf(concept.visual);
  const reel = concept.format === 'reel';
  return (
    <article className="flex flex-col gap-6 rounded-[26px] bg-paper-white/60 p-5 shadow-hairline md:p-7">
      <header className="flex flex-col gap-1.5">
        <span className="font-display text-[10px] tracking-[0.24em] text-smoke uppercase">
          {FORMAT_LABEL[concept.format] ?? concept.format} · {personaLink}
        </span>
        <h3 className="font-display text-[20px] leading-[1.25] tracking-[0.02em] text-ink-black">
          {concept.hook}
        </h3>
      </header>
      <div className="pb-4">
        {reel ? (
          <ReelPhone concept={concept} brand={brand} />
        ) : (
          <FeedPhone concept={concept} brand={brand} quotes={quotes} />
        )}
      </div>
      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-display text-[10px] tracking-[0.24em] text-smoke uppercase">
            {reel ? 'Storyboard' : 'The shots'}
          </span>
          {mood ? (
            <span className="rounded-full bg-ash-mist px-3 py-0.5 text-[14px] italic text-graphite">
              Mood: {mood}
            </span>
          ) : null}
        </div>
        <Storyboard beats={beats} seconds={reel ? 15 : beats.length * 3} />
        {notes.map((note) => (
          <p key={note} className="text-[15px] italic text-smoke">
            Before posting: {note[0].toLowerCase() + note.slice(1)}.
          </p>
        ))}
      </section>
      {used.length > 0 ? (
        <section className="flex flex-col gap-2">
          <span className="font-display text-[10px] tracking-[0.24em] text-smoke uppercase">
            Customer words it reuses
          </span>
          <ul className="flex flex-wrap gap-2">
            {used.map((p) => (
              <li key={p.id} className="rounded-full border border-gilt/60 px-3 py-1 text-[14px] italic">
                “{p.text}”
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  );
}
