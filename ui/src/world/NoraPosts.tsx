// Nora's posts as an Instagram profile: a grid of finished posts, each a real
// picture that shows the brand or the scene (a credited photo from the web, or
// Nora's drawing of the scene when no photo fits) with the hook over it,
// and a viewer with the caption and hashtags, related posts from the research,
// downloads, a different-photo search, and a box to tell Nora what to change.

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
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
  Image as ImageIcon,
  Lamp,
  ListChecks,
  Loader2,
  type LucideIcon,
  Plug,
  Search,
  Send,
  Shirt,
  Smartphone,
  Sparkles,
  Sun,
  Table2,
  Type,
  X,
} from 'lucide-react';
import { cn } from '../lib/cn';
import type { Concept, LanguagePhrase } from '../lib/api';
import {
  postUrls,
  useChoosePhoto,
  usePost,
  useRevisePosts,
  useSearchPhoto,
  type Post,
  type PostPhoto,
} from '../lib/nora';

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

function initials(name: string | null): string {
  if (!name) return '?';
  return name
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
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

function credit(photo: PostPhoto): string {
  if (photo.provider === 'illustration') return 'Drawn by Nora from the post’s scene, yours to use';
  return [photo.creator && `Photo: ${photo.creator}`, photo.license, photo.provider]
    .filter(Boolean)
    .join(' · ');
}

// ----------------------------------------------------------------- photo

/** The post's photo with its hook over it, as it would be published. */
function PostImage({ post, large = false }: { post: Post | undefined; large?: boolean }) {
  // Thumbnail first on the grid, the full photo in the viewer; on a load error
  // try the other one before giving up.
  const [failures, setFailures] = useState(0);
  const photo = post?.image ?? null;
  useEffect(() => setFailures(0), [photo?.url]);
  const order = photo
    ? (large ? [photo.url, photo.thumbnail] : [photo.thumbnail, photo.url]).filter(Boolean)
    : [];
  const src = (order[failures] as string | undefined) ?? null;
  const broken = Boolean(photo) && !src;
  return (
    <div className="relative aspect-[4/5] w-full overflow-hidden bg-ink-black">
      {src && !broken ? (
        <img
          src={src}
          alt={photo?.title || ''}
          onError={() => setFailures((n) => n + 1)}
          className="absolute inset-0 h-full w-full object-cover"
          loading="lazy"
        />
      ) : (
        <span className="absolute inset-0 flex items-center justify-center text-paper-white/50">
          {post && !post.searched ? (
            <Loader2 size={20} className="animate-spin" aria-label="Finding a photo" />
          ) : (
            <ImageIcon size={22} aria-hidden="true" />
          )}
        </span>
      )}
      <span className="absolute inset-x-0 bottom-0 h-3/5 bg-gradient-to-t from-[rgba(8,12,20,0.85)] to-transparent" />
      {post ? (
        <span
          className={cn(
            'absolute inset-x-0 bottom-0 p-4 font-semibold leading-[1.15] text-white',
            large ? 'p-7 text-[30px]' : 'text-[15px] md:text-[18px]',
          )}
        >
          {post.hook}
        </span>
      ) : null}
    </div>
  );
}

// ----------------------------------------------------------------- tiles

function Tile({ concept, onOpen }: { concept: Concept; onOpen: () => void }) {
  const post = usePost(concept.id).data;
  const Icon = FORMAT_ICON[concept.format];
  return (
    <button
      type="button"
      onClick={onOpen}
      data-post-tile
      aria-label={`Open post: ${post?.hook ?? concept.hook}`}
      className="group relative w-full overflow-hidden text-left focus-visible:z-10"
    >
      <PostImage post={post ?? { ...placeholder(concept) }} />
      {Icon ? (
        <Icon size={18} className="absolute top-3 right-3 text-white drop-shadow" aria-hidden="true" />
      ) : null}
      <span
        className="absolute top-3 left-3 flex h-7 w-7 items-center justify-center rounded-full bg-paper-white/90 text-[11px] font-semibold text-ink-black"
        title={concept.persona_name ? `Made for ${concept.persona_name}` : undefined}
      >
        {initials(concept.persona_name)}
      </span>
      {post?.revisions ? (
        <span className="absolute top-3 left-12 rounded-full bg-paper-white/90 px-2 py-0.5 text-[11px] font-medium text-ink-black">
          Revised
        </span>
      ) : null}
      <span className="absolute inset-0 bg-ink-black/0 transition-colors group-hover:bg-ink-black/15" />
    </button>
  );
}

/** A post-shaped stand-in while the real one loads. */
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
    created_at: concept.created_at,
  };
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
            <strong className="text-ink-black">{concepts.length}</strong>{' '}
            {concepts.length === 1 ? 'post' : 'posts'} ·{' '}
            <strong className="text-ink-black">{people.length}</strong>{' '}
            {people.length === 1 ? 'persona' : 'personas'}
          </span>
          <span className="text-[15px] italic text-smoke">
            Drafted by Nora. Pictures show the brand or the scene, credited to their source, or
            Nora draws the scene when no photo fits. Ready to download.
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
        {shown.map((concept) => (
          <Tile key={concept.id} concept={concept} onOpen={() => setOpen(concepts.indexOf(concept))} />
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

// ---------------------------------------------------------- photo picker

function PhotoPicker({ post }: { post: Post }) {
  const choose = useChoosePhoto(post.id);
  const search = useSearchPhoto(post.id);
  const [query, setQuery] = useState('');
  function submit(event: FormEvent) {
    event.preventDefault();
    if (query.trim()) search.mutate(query.trim());
  }
  return (
    <div className="flex flex-col gap-2 bg-ink-black px-3 py-3">
      {post.candidates.length > 1 ? (
        <div className="flex gap-1.5 overflow-x-auto" role="group" aria-label="Other photos">
          {post.candidates.map((photo, i) => (
            <button
              key={`${photo.url}-${i}`}
              type="button"
              onClick={() => choose.mutate(i)}
              aria-pressed={post.chosen === i}
              title={photo.title}
              className={cn(
                'relative h-14 w-11 shrink-0 overflow-hidden rounded-[4px] opacity-70 hover:opacity-100',
                post.chosen === i && 'opacity-100 ring-2 ring-white',
              )}
            >
              <img src={photo.thumbnail ?? photo.url} alt="" className="h-full w-full object-cover" loading="lazy" />
            </button>
          ))}
        </div>
      ) : null}
      <form onSubmit={submit} className="flex items-center gap-2 rounded-[8px] bg-white/10 px-2.5 py-1.5">
        <Search size={13} className="text-white/60" aria-hidden="true" />
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={post.image_query ? `Searched “${post.image_query}”. Try other words` : 'Find a different photo'}
          aria-label="Search for a different photo"
          className="min-w-0 flex-1 bg-transparent text-[13px] text-white outline-none placeholder:text-white/50"
        />
        {search.isPending ? <Loader2 size={13} className="animate-spin text-white" /> : null}
      </form>
      {search.error ? <span className="text-[12px] text-white/80">{search.error.message}</span> : null}
      {post.image ? (
        <a
          href={post.image.source_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-[11px] text-white/70 hover:text-white"
        >
          {credit(post.image) || 'Photo source'} <ExternalLink size={10} aria-hidden="true" />
        </a>
      ) : null}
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
  concepts: Concept[];
  index: number;
  onIndex: (index: number) => void;
  onClose: () => void;
  brand: string;
  phrases: Map<string, LanguagePhrase>;
}

/** One post at a time: the photo, then caption, references, downloads and Nora. */
function PostViewer({ concepts, index, onIndex, onClose, brand, phrases }: PostViewerProps) {
  const navigate = useNavigate();
  const dialog = useRef<HTMLDivElement>(null);
  const concept = concepts[index];
  const post = usePost(concept.id).data ?? placeholder(concept);
  const used = post.phrase_ids.map((id) => phrases.get(id)).filter(Boolean) as LanguagePhrase[];
  const { beats, notes } = useMemo(() => shotsOf(post.visual), [post.visual]);
  const [shots, setShots] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => setShots(false), [concept.id]);

  const prev = useCallback(() => onIndex((index - 1 + concepts.length) % concepts.length), [concepts.length, index, onIndex]);
  const next = useCallback(() => onIndex((index + 1) % concepts.length), [concepts.length, index, onIndex]);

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
        <div className="flex flex-col bg-ink-black md:w-[48%] md:overflow-y-auto">
          <PostImage post={post} large />
          <PhotoPicker post={post} />
        </div>

        <div className="flex min-h-0 flex-1 flex-col">
          <div className="flex items-center gap-3 border-b border-ink-black/10 px-4 py-3">
            <Avatar brand={brand} size={32} />
            <div className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="text-[15px] font-semibold text-ink-black">{handleOf(brand)}</span>
              <span className="text-[13px] text-smoke">
                {FORMAT_LABEL[post.format] ?? 'Post'} · draft, not yet posted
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
              <a
                href={postUrls.png(post.id)}
                className="inline-flex items-center gap-1.5 rounded-full bg-ink-black px-4 py-2 text-[13px] font-semibold text-paper-white hover:opacity-90"
              >
                <Download size={14} aria-hidden="true" /> Download image
              </a>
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
                <span className="text-[12px] font-semibold tracking-[0.08em] text-smoke uppercase">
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
                <span className="text-[12px] font-semibold tracking-[0.08em] text-smoke uppercase">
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
                <span className="text-[12px] font-semibold tracking-[0.08em] text-smoke uppercase">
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
    </div>,
    document.body,
  );
}
