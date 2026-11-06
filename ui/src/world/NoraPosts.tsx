// Nora's ideas: each one drawn as an engraved plate of its scene in the
// brand's colours (the same line art as the room backdrops), with the hook,
// the caption, who it is for and the format. A viewer adds the caption and
// hashtags, related posts from the research, downloads, "use your own image"
// (upload or paste a link, then it is ready to post) and a box to tell Nora
// what to change.

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type MouseEvent as ReactMouseEvent } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlarmClock,
  Camera,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Columns2,
  Copy,
  DoorOpen,
  Download,
  ExternalLink,
  Feather,
  Footprints,
  GalleryHorizontal,
  Hand,
  Lamp,
  Link2,
  ListChecks,
  Loader2,
  type LucideIcon,
  Plug,
  Send,
  Shirt,
  Smartphone,
  Sparkles,
  Sun,
  Table2,
  Type,
  Upload,
  X,
  Play,
} from 'lucide-react';
import { cn } from '../lib/cn';
import type { Concept, LanguagePhrase } from '../lib/api';
import {
  postUrls,
  useClearOwnImage,
  useOwnImageLink,
  useOwnImageUpload,
  usePosts,
  useRevisePosts,
  type Post,
} from '../lib/nora';
import { useBrand, useStatus } from '../lib/queries';
import { categoryOf, type Category } from './personaItems';
import { useConcepts } from '../lib/queries';
import { framesOf, IdeaArt } from './IdeaArt';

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

function handleOf(brand: string): string {
  return brand.toLowerCase().replace(/[^a-z0-9]+/g, '') || 'brand';
}

const FORMAT_ICON: Record<string, LucideIcon> = {
  reel: Clapperboard,
  carousel: GalleryHorizontal,
};

const FORMAT_LABEL: Record<string, string> = {
  reel: 'Reel',
  carousel: 'Carousel',
};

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

// ------------------------------------------------------------------ art

/** The words that decide the drawing: what the idea shows and says. */
function sceneText(post: Pick<Post, 'visual' | 'hook' | 'caption'>): string {
  return `${post.visual} ${post.hook} ${post.caption}`;
}

/** The idea's picture. A single post is one image; a carousel clicks through its
 * frames; a reel shows its first frame and opens into a storyboard. */
function IdeaPicture({
  post,
  colours,
  large = false,
  svgRef,
}: {
  post: Post;
  colours: Colours;
  large?: boolean;
  svgRef?: (el: SVGSVGElement | null) => void;
}) {
  const frames = post.own_image ? [] : framesOf(post);
  const [at, setAt] = useState(0);
  const index = Math.min(at, Math.max(frames.length - 1, 0));
  const carousel = post.format === 'carousel' && frames.length > 1;
  const reel = post.format === 'reel' && frames.length > 0;
  const go = (event: ReactMouseEvent, next: number) => {
    event.stopPropagation();
    setAt((next + frames.length) % frames.length);
  };
  return (
    <div className="relative aspect-[4/5] w-full overflow-hidden bg-[#f7f1e3]">
      {post.own_image ? (
        <img src={post.own_image.url} alt="Your picture" className="absolute inset-0 h-full w-full object-cover" />
      ) : (
        <span ref={(el) => svgRef?.(el?.querySelector('svg') ?? null)} className="absolute inset-0">
          <IdeaArt
            text={sceneText(post)}
            brand={colours.main}
            second={colours.second}
            category={colours.category}
            className="h-full w-full"
            title={post.hook}
            frame={frames[index] ?? null}
          />
        </span>
      )}
      {reel && !large ? (
        <span className="absolute top-[68%] left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-center whitespace-nowrap gap-2 rounded-full bg-ink-black/85 py-2 pr-4 pl-3 text-[13px] font-semibold text-white">
          <Play size={15} fill="currentColor" aria-hidden="true" /> See the storyboard
        </span>
      ) : null}
      {carousel ? (
        <>
          <button type="button" onClick={(e) => go(e, index - 1)} aria-label="Previous picture" className="absolute top-[38%] left-2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full bg-white/90 text-ink-black shadow-sm hover:bg-white">
            <ChevronLeft size={19} />
          </button>
          <button type="button" onClick={(e) => go(e, index + 1)} aria-label="Next picture" className="absolute top-[38%] right-2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full bg-white/90 text-ink-black shadow-sm hover:bg-white">
            <ChevronRight size={19} />
          </button>
        </>
      ) : null}
      {/* A solid band under the picture, never a grey wash over it. */}
      <span className={cn('absolute inset-x-0 bottom-0 flex flex-col gap-2 bg-[#1f1a17] font-semibold leading-[1.2] text-white [overflow-wrap:anywhere]', large ? 'p-6 text-[24px]' : 'p-4 text-[15px] md:text-[17px]')}>
        {carousel ? frames[index].words : post.hook}
        {carousel ? (
          <span className="flex gap-1.5" aria-label={`Picture ${index + 1} of ${frames.length}`}>
            {frames.map((frame, i) => (
              <span key={frame.label + frame.words} className={cn('h-1.5 w-1.5 rounded-full', i === index ? 'bg-white' : 'bg-white/35')} />
            ))}
          </span>
        ) : null}
      </span>
    </div>
  );
}

/** A reel isn't filmed here: its storyboard, and where to turn it into a video. */
function ReelStoryboard({ post, colours }: { post: Post; colours: Colours }) {
  const frames = framesOf(post);
  return (
    <div className="flex flex-col gap-3 bg-paper-white p-4">
      <h4 className="text-[14px] font-semibold text-ink-black">Storyboard</h4>
      <ol className="grid grid-cols-3 gap-2">
        {frames.map((frame, i) => (
          <li key={frame.label + frame.words} className="flex min-w-0 flex-col gap-1.5">
            <span className="block overflow-hidden rounded-[8px] ring-1 ring-black/10">
              <IdeaArt text={sceneText(post)} brand={colours.main} second={colours.second} category={colours.category} className="block w-full" title={frame.words} frame={frame} />
            </span>
            <span className="text-[12px] leading-[1.3] text-graphite">
              <span className="font-mono text-[11px] text-smoke">0:{String(i * 3).padStart(2, '0')} </span>
              {frame.words}
            </span>
          </li>
        ))}
      </ol>
      <div className="flex flex-col gap-1 rounded-[10px] bg-ash-mist px-3 py-2.5 text-[13px] leading-[1.4] text-graphite">
        <span className="font-semibold text-ink-black">Want it as a video?</span>
        <span>
          Film it from this storyboard and edit in{' '}
          <a href="https://www.capcut.com" target="_blank" rel="noreferrer" className="text-signal-blue underline">CapCut</a>{' '}
          or{' '}
          <a href="https://www.canva.com/video-editor/" target="_blank" rel="noreferrer" className="text-signal-blue underline">Canva</a>
          . Need more frames or different visuals? Ask Nora below.
        </span>
      </div>
    </div>
  );
}

interface Colours {
  main: string | null;
  second: string | null;
  /** What the brand sells, so the drawings show its world (burgers, a Dyson…). */
  category: Category;
}

function useColours(): Colours {
  const brand = useBrand().data;
  const company = useStatus().data?.company ?? '';
  // Unknown brands are read from what their own posts talk about.
  const said = (useConcepts().data ?? []).map((c) => `${c.visual} ${c.caption}`).join(' ');
  return {
    main: brand?.accent ?? null,
    second: brand?.accent2 ?? null,
    category: categoryOf(company, `${brand?.name ?? ''} ${company} ${said}`),
  };
}

/** Draw the plate and the hook into a 1080×1350 PNG in the browser. */
async function downloadPlate(svg: SVGSVGElement, post: Post, handle: string): Promise<void> {
  const markup = new XMLSerializer().serializeToString(svg);
  const url = URL.createObjectURL(new Blob([markup], { type: 'image/svg+xml' }));
  try {
    const image = new Image();
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error('could not draw the picture'));
      image.src = url;
    });
    const canvas = document.createElement('canvas');
    canvas.width = 1080;
    canvas.height = 1350;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(image, 0, 0, 1080, 1350);
    const shade = ctx.createLinearGradient(0, 700, 0, 1350);
    shade.addColorStop(0, 'rgba(20,14,8,0)');
    shade.addColorStop(1, 'rgba(20,14,8,0.9)');
    ctx.fillStyle = shade;
    ctx.fillRect(0, 700, 1080, 650);
    ctx.fillStyle = '#ffffff';
    ctx.font = '700 66px "Helvetica Neue", Arial, sans-serif';
    const words = post.hook.split(/\s+/);
    const lines: string[] = [];
    for (const word of words) {
      const trial = lines.length ? `${lines[lines.length - 1]} ${word}` : word;
      if (lines.length && ctx.measureText(trial).width <= 920) lines[lines.length - 1] = trial;
      else lines.push(word);
    }
    const shown = lines.slice(0, 5);
    shown.forEach((line, i) => ctx.fillText(line, 80, 1350 - 120 - (shown.length - 1 - i) * 80));
    ctx.font = '500 30px "Helvetica Neue", Arial, sans-serif';
    ctx.fillStyle = 'rgba(255,255,255,0.75)';
    ctx.fillText(`@${handle}`, 80, 1310);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'));
    if (!blob) return;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `${post.hook.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40) || 'idea'}.png`;
    link.click();
    URL.revokeObjectURL(link.href);
  } finally {
    URL.revokeObjectURL(url);
  }
}

// ----------------------------------------------------------------- cards

/** A post-shaped stand-in from the concept, before the post list arrives. */
function placeholder(concept: Concept): Post {
  return {
    id: concept.id,
    persona_id: concept.persona_id,
    persona_name: concept.persona_name ?? null,
    format: concept.format,
    hook: concept.hook,
    caption: concept.caption,
    hashtags: [],
    visual: concept.visual,
    phrase_ids: concept.phrase_ids,
    image: null,
    candidates: [],
    chosen: 0,
    image_query: null,
    searched: false,
    references: [],
    searches: [],
    revisions: 0,
    nora_note: null,
    own_image: null,
    created_at: concept.created_at,
  };
}

function firstSentence(text: string): string {
  const one = text.replace(/#\w+/g, '').replace(/\s+/g, ' ').trim().split(/(?<=[.!?])\s/)[0] ?? '';
  return one.length > 130 ? `${one.slice(0, 127).trimEnd()}…` : one;
}

function IdeaCard({ post, colours, onOpen }: { post: Post; colours: Colours; onOpen: () => void }) {
  const Icon = FORMAT_ICON[post.format];
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(event) => {
        if (event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) {
          event.preventDefault();
          onOpen();
        }
      }}
      data-post-tile
      aria-label={`Open idea: ${post.hook}`}
      className="group flex min-w-0 cursor-pointer flex-col overflow-hidden rounded-[14px] bg-paper-white text-left shadow-hairline transition-shadow hover:shadow-glow"
    >
      <div className="relative">
        <IdeaPicture post={post} colours={colours} />
        <span className="absolute top-3 left-3 inline-flex items-center gap-1 rounded-full bg-paper-white/90 px-2.5 py-1 text-[12px] font-semibold text-ink-black">
          {Icon ? <Icon size={13} aria-hidden="true" /> : null}
          {FORMAT_LABEL[post.format] ?? 'Single post'}
        </span>
        {post.own_image ? (
          <span className="absolute top-3 right-3 rounded-full bg-paper-white/90 px-2.5 py-1 text-[12px] font-semibold text-ink-black">
            Ready to post
          </span>
        ) : null}
      </div>
      <div className="flex min-w-0 flex-col gap-1.5 p-4">
        <p className="line-clamp-2 text-[14px] leading-[1.4] text-graphite [overflow-wrap:anywhere]">{firstSentence(post.caption)}</p>
        {post.persona_name ? (
          <span className="text-[13px] text-smoke">
            For <span className="font-medium text-ink-black">{post.persona_name}</span>
          </span>
        ) : null}
      </div>
    </div>
  );
}

interface PostGridProps {
  concepts: Concept[];
  brand: string;
  phrases: Map<string, LanguagePhrase>;
}

/** Nora's ideas: an engraved picture of each, who it is for, and a viewer. */
export function PostGrid({ concepts, brand, phrases }: PostGridProps) {
  const listed = usePosts().data;
  const colours = useColours();
  const byId = useMemo(() => new Map((listed ?? []).map((p) => [p.id, p])), [listed]);
  const posts = concepts.map((c) => byId.get(c.id) ?? placeholder(c));
  const [persona, setPersona] = useState<string>('all');
  const [open, setOpen] = useState<number | null>(null);
  const people = useMemo(() => {
    const seen = new Map<string, string>();
    posts.forEach((p) => {
      if (p.persona_name && !seen.has(p.persona_id)) seen.set(p.persona_id, p.persona_name);
    });
    return [...seen.entries()];
  }, [posts]);
  const shown = persona === 'all' ? posts : posts.filter((p) => p.persona_id === persona);

  return (
    <div className="force-light flex flex-col gap-5">
      {people.length > 1 ? (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by persona">
          {[['all', 'Everyone'] as [string, string], ...people].map(([id, name]) => (
            <button
              key={id}
              type="button"
              aria-pressed={persona === id}
              onClick={() => setPersona(id)}
              className={cn(
                'rounded-full px-4 py-1.5 text-[14px] transition-colors',
                persona === id ? 'bg-ink-black text-paper-white' : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
              )}
            >
              {id === 'all' ? `Everyone (${posts.length})` : name.split(' ')[0]}
            </button>
          ))}
        </div>
      ) : null}

      <div className="grid w-full grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((post) => (
          <IdeaCard key={post.id} post={post} colours={colours} onOpen={() => setOpen(posts.indexOf(post))} />
        ))}
      </div>

      {open !== null && posts[open] ? (
        <PostViewer posts={posts} index={open} onIndex={setOpen} onClose={() => setOpen(null)} brand={brand} phrases={phrases} colours={colours} />
      ) : null}
    </div>
  );
}

// ------------------------------------------------------------ own image

/** "Found a picture you like?": upload it or paste its link to make the post. */
function OwnImage({ post }: { post: Post }) {
  const upload = useOwnImageUpload(post.id);
  const link = useOwnImageLink(post.id);
  const clear = useClearOwnImage(post.id);
  const input = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState('');
  const busy = upload.isPending || link.isPending || clear.isPending;
  const error = upload.error?.message ?? link.error?.message ?? null;
  function submit(event: FormEvent) {
    event.preventDefault();
    if (url.trim()) link.mutate(url.trim(), { onSuccess: () => setUrl('') });
  }
  return (
    <div className="flex flex-col gap-2 bg-ink-black px-4 py-3 text-white">
      <span className="text-[13px] leading-[1.4] text-white/85">
        {post.own_image
          ? 'Using your picture. The download is ready to post.'
          : 'Found a picture you like? Upload it and I’ll make it ready to post.'}
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={busy}
          className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-[13px] font-semibold text-ink-black disabled:opacity-50"
        >
          {upload.isPending ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} aria-hidden="true" />}
          {post.own_image ? 'Use a different picture' : 'Use your own image'}
        </button>
        {post.own_image ? (
          <button type="button" onClick={() => clear.mutate()} disabled={busy} className="text-[13px] text-white/75 underline hover:text-white">
            Back to Nora’s drawing
          </button>
        ) : null}
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) upload.mutate(file);
            event.target.value = '';
          }}
        />
      </div>
      <form onSubmit={submit} className="flex items-center gap-2 rounded-[8px] bg-white/10 px-2.5 py-1.5">
        <Link2 size={13} className="text-white/60" aria-hidden="true" />
        <input
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="Or paste an image link"
          aria-label="Image link"
          className="min-w-0 flex-1 bg-transparent text-[13px] text-white outline-none placeholder:text-white/50"
        />
        {link.isPending ? <Loader2 size={13} className="animate-spin" /> : null}
      </form>
      {error ? <span className="text-[12px] text-white/80">{error}</span> : null}
    </div>
  );
}

// ------------------------------------------------------------ talk to Nora

/** "Tell Nora what you don't like": she rewrites and answers (uses AI credits). */
export function NoraFeedback({ ids, compact = false }: { ids?: string[]; compact?: boolean }) {
  const revise = useRevisePosts();
  const [draft, setDraft] = useState('');
  const [thread, setThread] = useState<{ from: 'you' | 'nora'; text: string }[]>([]);
  function submit(event: FormEvent) {
    event.preventDefault();
    const feedback = draft.trim();
    if (!feedback || revise.isPending) return;
    setThread((t) => [...t, { from: 'you', text: feedback }]);
    setDraft('');
    revise.mutate(
      { feedback, ids },
      {
        onSuccess: (data) =>
          setThread((t) => [
            ...t,
            {
              from: 'nora',
              text:
                (data.reply || 'Done.') +
                (data.changed.length
                  ? ` (${data.changed.length} post${data.changed.length === 1 ? '' : 's'} updated)`
                  : ' (nothing changed)'),
            },
          ]),
        onError: (error) =>
          setThread((t) => [...t, { from: 'nora', text: `Sorry, that did not work: ${error.message}` }]),
      },
    );
  }
  return (
    <div className={cn('flex flex-col gap-2', !compact && 'rounded-[14px] bg-paper-white p-4 shadow-hairline')}>
      {!compact ? (
        <span className="flex items-center gap-2 text-[15px] font-semibold text-ink-black">
          <Feather size={15} className="text-signal-blue" aria-hidden="true" /> Work with Nora
        </span>
      ) : null}
      {thread.length ? (
        <ul className="flex max-h-48 flex-col gap-1.5 overflow-y-auto" data-lenis-prevent>
          {thread.map((line, i) => (
            <li
              key={i}
              className={cn(
                'max-w-[90%] rounded-[10px] px-3 py-1.5 text-[14px] leading-[1.4]',
                line.from === 'you'
                  ? 'self-end bg-ink-black text-paper-white'
                  : 'self-start bg-ash-mist text-ink-black',
              )}
            >
              {line.from === 'nora' ? <span className="font-semibold">Nora: </span> : null}
              {line.text}
            </li>
          ))}
        </ul>
      ) : null}
      <form onSubmit={submit} className="flex items-center gap-2 rounded-[10px] border border-ink-black/15 bg-paper-white px-3 py-1.5">
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={ids?.length === 1 ? 'Tell Nora what you don’t like about this post' : 'Tell Nora what you think of these posts'}
          aria-label="Feedback for Nora"
          maxLength={1500}
          className="min-w-0 flex-1 bg-transparent py-1.5 text-[14px] text-ink-black outline-none placeholder:text-smoke"
        />
        <button
          type="submit"
          disabled={!draft.trim() || revise.isPending}
          aria-label="Send to Nora"
          className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-ink-black text-paper-white disabled:opacity-30"
        >
          {revise.isPending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
        </button>
      </form>
      <span className="text-[11px] text-smoke">
        {revise.isPending ? 'Nora is rewriting…' : 'Nora rewrites the posts and explains. Each message uses a little AI credit.'}
      </span>
    </div>
  );
}

// ----------------------------------------------------------------- viewer

interface PostViewerProps {
  posts: Post[];
  index: number;
  onIndex: (index: number) => void;
  onClose: () => void;
  brand: string;
  phrases: Map<string, LanguagePhrase>;
  colours: Colours;
}

/** One idea at a time: the picture, then caption, downloads, references and Nora. */
function PostViewer({ posts, index, onIndex, onClose, brand, phrases, colours }: PostViewerProps) {
  const navigate = useNavigate();
  const dialog = useRef<HTMLDivElement>(null);
  const post = posts[index];
  const svg = useRef<SVGSVGElement | null>(null);
  const used = post.phrase_ids.map((id) => phrases.get(id)).filter(Boolean) as LanguagePhrase[];
  const { beats, notes } = useMemo(() => shotsOf(post.visual), [post.visual]);
  const [shots, setShots] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => setShots(false), [post.id]);

  const prev = useCallback(() => onIndex((index - 1 + posts.length) % posts.length), [posts.length, index, onIndex]);
  const next = useCallback(() => onIndex((index + 1) % posts.length), [posts.length, index, onIndex]);

  // Esc closes, arrows move between posts (outside text boxes), Tab stays inside.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    dialog.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus();
    const onKey = (event: KeyboardEvent) => {
      const typing = (event.target as HTMLElement).closest('input, textarea');
      if (event.key === 'Escape') onClose();
      if (!typing && event.key === 'ArrowRight') next();
      if (!typing && event.key === 'ArrowLeft') prev();
      if (event.key === 'Tab' && dialog.current) {
        const items = [...dialog.current.querySelectorAll<HTMLElement>('button, a[href], input, [tabindex]:not([tabindex="-1"])')];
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

  const tags = post.hashtags.filter((t) => !post.caption.includes(`#${t}`));
  const copy = async () => {
    const text = `${post.hook}\n\n${post.caption}${tags.length ? `\n\n${tags.map((t) => `#${t}`).join(' ')}` : ''}`;
    try {
      await navigator.clipboard.writeText(text);
      setToast('Caption copied');
    } catch {
      setToast('Copy did not work in this browser');
    }
  };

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
        aria-label="Previous post"
        className="absolute left-3 hidden h-11 w-11 items-center justify-center rounded-full bg-paper-white/90 text-ink-black md:flex"
      >
        <ChevronLeft size={22} />
      </button>
      <button
        type="button"
        onClick={next}
        aria-label="Next post"
        className="absolute right-3 hidden h-11 w-11 items-center justify-center rounded-full bg-paper-white/90 text-ink-black md:flex"
      >
        <ChevronRight size={22} />
      </button>

      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-label={`Post: ${post.hook}`}
        data-post-viewer
        className="force-light flex max-h-full w-full max-w-[980px] flex-col overflow-y-auto rounded-[18px] bg-paper-white shadow-2xl md:flex-row md:overflow-hidden"
      >
        <div className="flex flex-col bg-ink-black md:w-[46%] md:overflow-y-auto">
          <IdeaPicture post={post} colours={colours} large svgRef={(el) => (svg.current = el)} />
          {post.format === 'reel' && !post.own_image ? <ReelStoryboard post={post} colours={colours} /> : null}
          <OwnImage post={post} />
        </div>

        <div className="flex min-h-0 flex-1 flex-col">
          <div className="flex items-center gap-3 border-b border-ink-black/10 px-4 py-3">
            <Avatar brand={brand} size={32} />
            <div className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="text-[15px] font-semibold text-ink-black">{handleOf(brand)}</span>
              <span className="text-[13px] text-smoke">
                {FORMAT_LABEL[post.format] ?? 'Single post'} · an idea, not yet posted
                {post.revisions ? ` · revised ${post.revisions}×` : ''}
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

          <div className="flex min-h-0 flex-1 flex-col gap-4 px-4 py-4 md:overflow-y-auto" data-lenis-prevent>
            <p className="whitespace-pre-line text-[16px] leading-[1.45] text-ink-black">
              <span className="font-semibold">{handleOf(brand)}</span> {post.caption}
              {tags.length ? (
                <span className="mt-1 block text-signal-blue">{tags.map((t) => `#${t}`).join(' ')}</span>
              ) : null}
            </p>
            {post.nora_note ? (
              <p className="rounded-[10px] bg-ash-mist px-3 py-2 text-[13px] text-graphite">
                <span className="font-semibold text-ink-black">Nora changed: </span>
                {post.nora_note}
              </p>
            ) : null}
            {post.persona_name ? (
              <Link to={`/personas/${post.persona_id}`} onClick={onClose} className="text-[14px] text-signal-blue hover:underline">
                Made for {post.persona_name}
              </Link>
            ) : null}

            <div className="flex flex-wrap gap-2">
              {post.own_image ? (
                <a
                  href={postUrls.png(post.id)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-ink-black px-4 py-2 text-[13px] font-semibold text-paper-white hover:opacity-90"
                >
                  <Download size={14} aria-hidden="true" /> Download post
                </a>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    if (svg.current) {
                      void downloadPlate(svg.current, post, handleOf(brand)).catch(() => setToast('Download did not work in this browser'));
                    }
                  }}
                  className="inline-flex items-center gap-1.5 rounded-full bg-ink-black px-4 py-2 text-[13px] font-semibold text-paper-white hover:opacity-90"
                >
                  <Download size={14} aria-hidden="true" /> Download drawing
                </button>
              )}
              <button
                type="button"
                onClick={() => void copy()}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink-black/20 px-4 py-2 text-[13px] font-semibold text-ink-black hover:border-ink-black/50"
              >
                <Copy size={14} aria-hidden="true" /> Copy caption
              </button>
              <a
                href={postUrls.caption(post.id)}
                download={`${post.id}.txt`}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink-black/20 px-4 py-2 text-[13px] font-semibold text-ink-black hover:border-ink-black/50"
              >
                <Download size={14} aria-hidden="true" /> Caption .txt
              </a>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  navigate(`/vera?variant=${encodeURIComponent(post.hook)}`);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink-black/20 px-4 py-2 text-[13px] font-semibold text-ink-black hover:border-ink-black/50"
              >
                <Check size={14} aria-hidden="true" /> Test with Vera
              </button>
            </div>

            {post.references.length ? (
              <div className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold text-smoke">
                  Related posts and campaigns in your research
                </span>
                {post.references.map((ref) => (
                  <a
                    key={ref.url}
                    href={ref.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-start gap-1.5 text-[14px] text-ink-black hover:text-signal-blue"
                  >
                    <ExternalLink size={13} className="mt-1 shrink-0" aria-hidden="true" />
                    <span>
                      {ref.title} <span className="text-smoke">· {ref.domain}</span>
                    </span>
                  </a>
                ))}
              </div>
            ) : null}
            {post.searches.length ? (
              <div className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold text-smoke">
                  See what others already post
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {post.searches.map((s) => (
                    <a
                      key={s.url}
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-[8px] border border-ink-black/15 px-2.5 py-1 text-[13px] text-ink-black hover:border-ink-black/40"
                    >
                      {s.label} on Instagram <ExternalLink size={11} aria-hidden="true" />
                    </a>
                  ))}
                </div>
              </div>
            ) : null}

            {used.length ? (
              <div className="flex flex-col gap-1.5">
                <span className="text-[12px] font-semibold text-smoke">
                  Customer words it reuses
                </span>
                {used.map((p) => (
                  <p key={p.id} className="text-[14px] italic text-graphite">
                    “{p.text}” <span className="not-italic text-[12px] text-smoke">· {p.sentiment}</span>
                  </p>
                ))}
              </div>
            ) : null}

            {beats.length ? (
              <div className="rounded-[12px] border border-ink-black/10">
                <button
                  type="button"
                  onClick={() => setShots((s) => !s)}
                  aria-expanded={shots}
                  className="flex w-full items-center justify-between px-3 py-2.5 text-[14px] font-semibold text-ink-black"
                >
                  {post.format === 'reel' ? `Shot list (${beats.length})` : 'Picture brief'}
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
                            {post.format === 'reel' ? (
                              <span className="font-mono text-[11px] text-smoke">
                                0:{String(i * 3 + 3).padStart(2, '0')}{' '}
                              </span>
                            ) : null}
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
          </div>

          <div className="border-t border-ink-black/10 px-4 py-3">
            <NoraFeedback key={post.id} ids={[post.id]} compact />
            <span className="mt-1 block text-[12px] text-smoke">
              {index + 1} of {posts.length} · use ← → to browse
            </span>
          </div>
        </div>
      </div>

      {toast ? (
        <div role="status" className="absolute bottom-6 left-1/2 -translate-x-1/2 rounded-full bg-paper-white px-4 py-2 text-[14px] text-ink-black shadow-lg">
          {toast}
        </div>
      ) : null}
    </div>,
    document.body,
  );
}
