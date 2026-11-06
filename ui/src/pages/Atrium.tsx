import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, DoorOpen, MessageCircle, Presentation } from 'lucide-react';
import { PageShell } from '../components/ui';
import { cn } from '../lib/cn';
import {
  useABTests,
  useBrand,
  useConcepts,
  useDeck,
  useDeliverables,
  useLanguage,
  useStatus,
} from '../lib/queries';
import { useBrandOff } from '../world/BrandTheme';
import { AgentSeal } from '../world/AgentSeal';
import {
  CompanyChips,
  CompanySearch,
  ResearchProgress,
  useActiveProject,
} from '../world/JunoDesk';
import { gsap, Marquee, MOTION_OK, SplitTitle } from '../world/motion';
import { ROOMS, type Room, type SceneKind } from '../world/rooms';
import { openTeamChat } from '../lib/agentChat';
import { Scene } from '../world/Scene';

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

// One short live line per door, counted from the project.
function useDoorNotes(): Partial<Record<SceneKind, string>> {
  const status = useStatus().data;
  const phrases = useLanguage().data;
  const concepts = useConcepts().data;
  const tests = useABTests().data;
  const deliverables = useDeliverables().data;
  const people = status?.personas.active ?? 0;
  return {
    atrium: status ? `${plural(status.evidence, 'source')} gathered` : undefined,
    library: status
      ? status.briefs
        ? `Presentation and brief ready${status.studies ? ` · ${plural(status.studies, 'study', 'studies')}` : ''}`
        : 'Researching'
      : undefined,
    agora: status ? (people ? `${plural(people, 'person', 'people')} to interview` : 'Waiting for research') : undefined,
    scriptorium:
      phrases && concepts
        ? concepts.length
          ? `${plural(concepts.length, 'post')} drafted${phrases.length ? ` · ${plural(phrases.length, 'phrase')}` : ''}`
          : 'Ready to write posts'
        : undefined,
    observatory: tests ? (tests.length ? `${plural(tests.length, 'test')} judged` : 'Ready for your first test') : undefined,
    archive: deliverables
      ? deliverables.length
        ? `${plural(deliverables.length, 'report')} to download`
        : 'Nothing bound yet'
      : undefined,
  };
}

function Door({
  room,
  note,
  isGuide,
  leaving,
  onEnter,
  index,
}: {
  room: Room;
  note?: string;
  isGuide: boolean;
  leaving: boolean;
  onEnter: () => void;
  index: number;
}) {
  return (
    <button
      type="button"
      onClick={onEnter}
      style={{ animationDelay: `${index * 70}ms` } as CSSProperties}
      className={cn(
        'room-enter group relative flex flex-col overflow-hidden text-left',
        'arch bg-paper-white shadow-glow transition-transform duration-300 hover:-translate-y-1',
        isGuide && 'shadow-[0_0_0_2px_var(--color-signal-blue)]',
        leaving && 'door-through z-30',
      )}
    >
      <div className="arch relative m-2 h-48 overflow-hidden">
        <Scene
          kind={room.id}
          className="absolute inset-0 h-full w-full transition-transform duration-700 group-hover:scale-110"
        />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,transparent_45%,rgba(22,21,19,0.55))]" />
        <span className="absolute top-1/2 left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-center gap-1.5 rounded-full bg-paper-white/90 px-3 py-1 text-[12px] font-medium text-ink-black opacity-0 transition-opacity group-hover:opacity-100">
          <DoorOpen size={12} aria-hidden="true" /> Enter
        </span>
      </div>
      <div className="-mt-9 flex justify-center">
        <AgentSeal room={room} size={58} />
      </div>
      <div className="flex flex-1 flex-col items-center gap-2 px-6 pt-3 pb-7 text-center">
        <span className="text-[12px] font-medium text-smoke">
          {room.id === 'agora' ? 'The Agora' : room.agent} · {room.label}
          {isGuide ? ' · suggested' : ''}
        </span>
        <h3 className="font-display text-[22px] leading-[1.2] text-ink-black">
          {room.name}
        </h3>
        <div className="gilt-rule w-8" aria-hidden="true" />
        <p className="text-[17px] leading-[1.35] text-graphite">{room.purpose}</p>
        <span className="mt-auto pt-2 text-[15px] italic text-signal-blue">
          {room.awake ? (note ?? ' ') : 'Still being built'}
        </span>
      </div>
    </button>
  );
}

/** The team: each agent as a card with what they have done so far. */
function Team({ onGo, notes }: { onGo: (room: Room) => void; notes: Partial<Record<SceneKind, string>> }) {
  return (
    <ul className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
      {ROOMS.map((room, i) => (
        <li key={room.id} className="room-enter min-w-0" style={{ animationDelay: `${i * 60}ms` } as CSSProperties}>
          <button
            type="button"
            onClick={() => onGo(room)}
            title={`Go to ${room.label}`}
            className="group flex h-full w-full min-w-0 items-center gap-3 rounded-[14px] bg-paper-white/80 px-3 py-2.5 text-left shadow-hairline transition-transform duration-300 hover:-translate-y-0.5"
          >
            <span className="agent-float shrink-0" style={{ animationDelay: `${i * 0.4}s` }}>
              <AgentSeal room={room} size={64} />
            </span>
            <span className="flex min-w-0 flex-col">
              <span className="text-[15px] font-semibold text-ink-black">{room.agent}</span>
              <span className="text-[12px] text-smoke">{room.id === 'atrium' ? 'Coordinator' : room.label}</span>
              <span className="line-clamp-2 min-h-[2.6em] break-words text-[11.5px] leading-[1.3] text-graphite">
              {room.awake ? (notes[room.id] ?? ' ') : 'Still being built'}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// Has this browser been here before? Lets Juno say "welcome back".
function useReturning(): boolean {
  const [returning] = useState(() => {
    try {
      const seen = window.localStorage.getItem('agora.seen') === '1';
      window.localStorage.setItem('agora.seen', '1');
      return seen;
    } catch {
      return false;
    }
  });
  return returning;
}

/** The deck's headline: the recommended route, or its first finding. */
function useHeadline(): string | null {
  const deck = useDeck().data;
  const story = deck?.slides.find((s) => s.kind === 'story');
  if (story) return story.title;
  const slide = deck?.slides.find((s) => s.kind === 'headline');
  if (!slide) return null;
  return slide.callout || ((slide.items ?? [])[0] as string | undefined) || null;
}

/** What is ready to use, each a way into its room, with one line of status. */
function Ready() {
  const status = useStatus().data;
  const deck = useDeck().data;
  const concepts = useConcepts().data;
  const slides = deck?.slides.length ?? 0;
  const people = status?.personas.active ?? 0;
  const posts = concepts?.length ?? 0;
  const rows: { to: string; title: string; note: string }[] = [
    {
      to: '/brief',
      title: 'Presentation',
      note: slides ? `${plural(slides, 'slide')}, from ${plural(status?.evidence ?? 0, 'source')}` : 'Being written',
    },
    {
      to: '/personas',
      title: 'Customers',
      note: people ? `${plural(people, 'person', 'people')} ready to interview` : 'Arrive once the research lands',
    },
    {
      to: '/scriptorium',
      title: 'Posts',
      note: posts ? `${plural(posts, 'post')} ready to download` : 'Drafted from what customers say',
    },
  ];
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-[13px] font-medium text-smoke">What’s ready</span>
      <ul className="flex flex-col divide-y divide-ink-black/8">
        {rows.map((row) => (
          <li key={row.to}>
            <Link to={row.to} className="group flex items-baseline gap-3 py-2.5">
              <span className="w-[104px] shrink-0 text-[15px] font-semibold text-ink-black">{row.title}</span>
              <span className="min-w-0 flex-1 truncate text-[14px] text-smoke group-hover:text-ink-black">{row.note}</span>
              <ArrowRight size={14} className="shrink-0 self-center text-smoke transition-transform group-hover:translate-x-0.5 group-hover:text-ink-black" aria-hidden="true" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface HeroProps {
  title: string;
  company: string | null;
  researching: boolean;
  /** Status hasn't loaded yet: hold the space instead of showing the wrong hero. */
  loading?: boolean;
}

function Hero({ title, company, researching, loading = false }: HeroProps) {
  const returning = useReturning();
  const navigate = useNavigate();
  const [newCompany, setNewCompany] = useState(false);
  const headline = useHeadline();
  const brand = useBrand().data;
  const brandOff = useBrandOff();
  const accent = brandOff ? null : (brand?.accent ?? null);
  const ref = useRef<HTMLElement>(null);
  // The words rise in on arrival and drift up as you scroll into the rooms.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      const scroll = { trigger: el, start: 'top top+=80', end: 'bottom top+=80', scrub: 0.6 };
      gsap.to(el.querySelector('[data-copy]'), { y: -80, opacity: 0.2, ease: 'none', scrollTrigger: scroll });
      gsap.from(el.querySelectorAll('[data-rise]'), {
        y: 28,
        opacity: 0,
        duration: 1.1,
        delay: 0.35,
        stagger: 0.1,
        ease: 'expo.out',
      });
    });
    return () => mm.revert();
  }, []);
  const studying = Boolean(company) && !newCompany;
  return (
    <section ref={ref} className="hero-surface relative overflow-hidden rounded-[20px] shadow-glow">
      {/* The engraved temple, faint behind the words. */}
      <div data-scene className="absolute inset-0 origin-[70%_60%]" aria-hidden="true">
        <Scene kind="atrium" className="h-full w-full opacity-20 [filter:grayscale(1)]" />
      </div>
      <div className="hero-scrim absolute inset-0" aria-hidden="true" />
      {/* The company's own colour, as a quiet rule along the top. */}
      {studying && accent ? (
        <span className="absolute inset-x-0 top-0 h-1" style={{ background: accent }} aria-hidden="true" />
      ) : null}
      <div
        data-copy
        className={cn(
          'relative grid min-h-[480px] grid-cols-1 gap-10 px-6 py-12 md:px-12 md:py-16',
          studying && 'lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:items-end',
        )}
      >
        {loading ? (
          <div className="min-h-[420px]" aria-busy="true" />
        ) : studying ? (
          <>
            <div className="flex min-w-0 flex-col gap-6">
              <span data-rise className="inline-flex items-center gap-2 text-[14px] font-medium text-smoke">
                {accent ? <span className="h-2 w-2 rounded-full" style={{ background: accent }} aria-hidden="true" /> : null}
                {researching ? 'Research in progress' : returning ? 'Your research' : 'Research ready'}
              </span>
              <SplitTitle
                key={title}
                text={title}
                delay={0.1}
                className="font-display text-[52px] leading-[0.98] tracking-[-0.02em] break-words text-ink-black md:text-[88px]"
              />
              {researching ? (
                <p data-rise className="max-w-[600px] text-[19px] leading-[1.45] text-graphite">
                  The team is on it. Each room fills in as its agent finishes.
                </p>
              ) : (
                // A fixed slot, so the hero doesn't jump when the deck arrives.
                <div data-rise className="flex min-h-[92px] max-w-[640px] flex-col gap-2 border-l-2 pl-5" style={{ borderColor: accent ?? 'var(--color-gilt)' }}>
                  <span className="text-[13px] font-medium text-smoke">{headline ? 'The headline' : 'In one place'}</span>
                  <p className="line-clamp-2 text-[20px] leading-[1.4] text-ink-black md:text-[22px]">
                    {headline ?? `Research, customers and content for ${title}.`}
                  </p>
                </div>
              )}
              <div data-rise className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => navigate('/brief')}
                  className="inline-flex items-center gap-2 rounded-[11px] bg-ink-black px-5 py-3 text-[15px] font-medium text-paper-white shadow-button hover:opacity-90"
                >
                  <Presentation size={16} aria-hidden="true" /> Open the presentation
                </button>
                <button
                  type="button"
                  onClick={openTeamChat}
                  className="inline-flex items-center gap-2 rounded-[11px] border border-ink-black/15 bg-paper-white px-5 py-3 text-[15px] font-medium text-ink-black hover:bg-ash-mist"
                >
                  <MessageCircle size={16} aria-hidden="true" /> Ask Juno
                </button>
              </div>
              <div data-rise className="flex flex-wrap gap-x-5 gap-y-2 text-[14px] text-smoke">
                <button type="button" onClick={() => setNewCompany(true)} className="hover:text-ink-black hover:underline">
                  Study another company or product
                </button>
                <Link to="/sources" className="hover:text-ink-black hover:underline">
                  Add your own files and links
                </Link>
              </div>
            </div>
            <div data-rise className="min-w-0">
              <Ready />
            </div>
          </>
        ) : (
          <div className="flex max-w-[860px] flex-col gap-6">
            <span data-rise className="text-[14px] font-medium text-smoke">
              {returning ? 'Welcome back' : 'Welcome to Juno'}
            </span>
            <SplitTitle
              text="Market research that talks back."
              delay={0.15}
              className="font-display text-[44px] leading-[1.04] tracking-[-0.01em] text-ink-black md:text-[76px]"
            />
            <p data-rise className="max-w-[620px] text-[19px] leading-[1.45] text-graphite md:text-[20px]">
              Name any company or product. Juno researches the market, builds customers you can interview,
              and drafts content you can test on them.
            </p>
            <div data-rise className="flex max-w-[640px] flex-col gap-3 pt-1">
              <CompanySearch />
              {company ? (
                <button
                  type="button"
                  onClick={() => setNewCompany(false)}
                  className="w-fit text-[14px] text-smoke hover:text-ink-black hover:underline"
                >
                  Back to {title}
                </button>
              ) : null}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

// On wide screens with a mouse, the doors line up as a corridor that slides
// sideways while the section is held in place. Phones, tablets and reduced
// motion get the plain grid: sideways scrolling is awkward there.
function useCorridor() {
  const section = useRef<HTMLElement>(null);
  const track = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = section.current;
    const row = track.current;
    if (!el || !row) return undefined;
    const mm = gsap.matchMedia();
    mm.add(`${MOTION_OK} and (min-width: 1100px) and (pointer: fine)`, () => {
      row.dataset.corridor = '';
      const distance = () => Math.max(0, row.scrollWidth - row.clientWidth);
      gsap.to(row, {
        x: () => -distance(),
        ease: 'none',
        scrollTrigger: {
          trigger: el,
          start: 'top top+=70',
          // Short hold: one screen of scrolling crosses the whole corridor.
          end: () => `+=${Math.min(distance(), window.innerHeight)}`,
          pin: true,
          scrub: 0.8,
          invalidateOnRefresh: true,
        },
      });
      return () => {
        delete row.dataset.corridor;
      };
    });
    return () => mm.revert();
  }, []);
  return { section, track };
}

export default function Atrium() {
  const navigate = useNavigate();
  const corridor = useCorridor();
  const phrases = useLanguage().data ?? [];
  const marquee = phrases
    .map((p) => p.text.trim())
    .filter((text) => text.length > 0 && text.length <= 90)
    .slice(0, 14)
    .map((text) => `“${text}”`);
  const status = useStatus().data;
  const notes = useDoorNotes();
  const { projects, active } = useActiveProject();
  const [leaving, setLeaving] = useState<SceneKind | null>(null);

  const company = status?.company ?? null;
  const colonAt = company ? company.indexOf(':') : -1;
  const title = company ? (colonAt > 0 ? company.slice(0, colonAt).trim() : company) : 'Who are we studying?';

  function enter(room: Room) {
    const reduce =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) {
      navigate(room.links[0].to);
      return;
    }
    setLeaving(room.id);
    window.setTimeout(() => navigate(room.links[0].to), 480);
  }

  return (
    <PageShell bare>
      <Hero title={title} company={company} researching={active?.job_status === 'running'} loading={!status} />

      <section className="flex flex-col gap-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="font-display text-[26px] text-ink-black md:text-[30px]">The team</h2>
          <span className="text-[14px] text-smoke">Click anyone to go to their room</span>
        </div>
        <Team onGo={enter} notes={notes} />
      </section>

      {marquee.length > 0 ? (
        <section className="-mx-4 flex flex-col gap-3 md:-mx-6">
          <span className="px-6 text-center text-[12px] font-medium text-smoke">
            Overheard in the Agora
          </span>
          <Marquee
            items={marquee}
            className="border-y border-gilt py-5"
            itemClassName="text-[26px] italic text-ink-black md:text-[32px]"
          />
        </section>
      ) : null}

      {projects.length > 1 ? (
        <div className="flex justify-center" data-no-reveal>
          <CompanyChips projects={projects} />
        </div>
      ) : null}
      {active ? <ResearchProgress project={active} /> : null}

      {/* GSAP wraps a pinned element in a spacer; this wrapper keeps that
          spacer out of React's way when sibling sections mount later. */}
      <div data-no-reveal>
      <section
        id="doors"
        ref={corridor.section}
        className="flex scroll-mt-24 flex-col gap-8"
      >
        <div className="flex flex-col items-center gap-3 text-center">
          <span className="text-[12px] font-medium text-smoke">
            Choose a door
          </span>
          <SplitTitle
            as="h2"
            text="The rooms"
            onScroll
            className="font-display text-[34px] text-ink-black"
          />
          <div className="gilt-rule w-10" aria-hidden="true" />
        </div>
        <div
          ref={corridor.track}
          className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3 data-[corridor]:flex data-[corridor]:overflow-visible data-[corridor]:[&>*]:w-[360px] data-[corridor]:[&>*]:shrink-0"
        >
          {ROOMS.map((room, i) => (
            <Door
              key={room.id}
              room={room}
              index={i}
              note={notes[room.id]}
              isGuide={false}
              leaving={leaving === room.id}
              onEnter={() => enter(room)}
            />
          ))}
        </div>
      </section>
      </div>

      {leaving ? (
        <div className="veil pointer-events-none fixed inset-0 z-40 bg-paper-white" aria-hidden="true" />
      ) : null}
    </PageShell>
  );
}
