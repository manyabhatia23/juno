import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, DoorOpen, MessageCircle, Presentation } from 'lucide-react';
import { PageShell } from '../components/ui';
import { cn } from '../lib/cn';
import {
  useABTests,
  useConcepts,
  useDeliverables,
  useLanguage,
  useStatus,
} from '../lib/queries';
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
  return {
    atrium: status ? `${plural(status.evidence, 'source')} gathered` : undefined,
    library: status
      ? `${plural(status.briefs, 'brief')} · ${plural(status.studies, 'study', 'studies')}`
      : undefined,
    agora: status ? `${plural(status.personas.active, 'person', 'people')} waiting` : undefined,
    scriptorium:
      phrases && concepts
        ? `${plural(phrases.length, 'phrase')} · ${plural(concepts.length, 'concept')}`
        : undefined,
    observatory: tests ? `${plural(tests.length, 'test')} judged` : undefined,
    archive: deliverables ? `${plural(deliverables.length, 'deliverable')} kept` : undefined,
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
        <span className="absolute top-1/2 left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-center gap-1.5 rounded-full bg-paper-white/90 px-3 py-1 text-[12px] font-medium tracking-[0.04em] text-ink-black uppercase opacity-0 transition-opacity group-hover:opacity-100">
          <DoorOpen size={12} aria-hidden="true" /> Enter
        </span>
      </div>
      <div className="-mt-9 flex justify-center">
        <AgentSeal room={room} size={58} />
      </div>
      <div className="flex flex-1 flex-col items-center gap-2 px-6 pt-3 pb-7 text-center">
        <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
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

function Council({ onGo }: { onGo: (room: Room) => void }) {
  return (
    <ul className="flex flex-wrap items-end justify-center gap-4 md:gap-7">
      {ROOMS.map((room, i) => (
        <li key={room.id}>
          <button
            type="button"
            onClick={() => onGo(room)}
            title={`Go to ${room.label}`}
            className="group flex flex-col items-center gap-1.5"
          >
            {/* Stagger the bob so the council breathes rather than marches. */}
            <span className="agent-float transition-transform group-hover:-translate-y-1" style={{ animationDelay: `${i * 0.4}s` }}>
              <AgentSeal room={room} size={56} inverse />
            </span>
            <span className="text-[13px] font-semibold text-ink-black">{room.agent}</span>
            <span className="text-[12px] text-smoke group-hover:text-ink-black">{room.label}</span>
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

/** Big headline numbers, each a way into the room it counts. */
function HeroStats({ onGo }: { onGo: (room: Room) => void }) {
  const status = useStatus().data;
  const concepts = useConcepts().data;
  const stats: { value: number | undefined; label: string; room: SceneKind }[] = [
    { value: status?.evidence, label: 'sources read', room: 'library' },
    { value: status?.personas.active, label: 'customers to talk to', room: 'agora' },
    { value: concepts?.length, label: 'posts drafted', room: 'scriptorium' },
  ];
  return (
    <dl className="grid grid-cols-3 gap-2 sm:gap-6">
      {stats.map((stat) => {
        const room = ROOMS.find((r) => r.id === stat.room);
        return (
          <button
            key={stat.label}
            type="button"
            onClick={() => room && onGo(room)}
            className="group flex flex-col items-start gap-1 border-t border-ink-black/15 pt-3 text-left"
          >
            <dd className="font-display text-[34px] leading-none text-ink-black tabular-nums sm:text-[48px]">
              {stat.value ?? '–'}
            </dd>
            <dt className="flex items-center gap-1 text-[13px] text-smoke group-hover:text-ink-black sm:text-[14px]">
              {stat.label}
              <ArrowRight size={12} className="opacity-0 transition-opacity group-hover:opacity-100" aria-hidden="true" />
            </dt>
          </button>
        );
      })}
    </dl>
  );
}

interface HeroProps {
  title: string;
  company: string | null;
  researching: boolean;
  onGo: (room: Room) => void;
  children: ReactNode;
}

function Hero({ title, company, researching, onGo, children }: HeroProps) {
  const returning = useReturning();
  const navigate = useNavigate();
  const [newCompany, setNewCompany] = useState(false);
  const ref = useRef<HTMLElement>(null);
  // Scrolling down walks you into the garden: the scene swells toward the
  // temple, the words drift up and fade, the council rises to meet you.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      const scroll = { trigger: el, start: 'top top+=80', end: 'bottom top+=80', scrub: 0.6 };
      gsap.to(el.querySelector('[data-scene]'), { scale: 1.35, yPercent: 8, ease: 'none', scrollTrigger: scroll });
      gsap.to(el.querySelector('[data-copy]'), { y: -140, opacity: 0, ease: 'none', scrollTrigger: scroll });
      gsap.to(el.querySelector('[data-council]'), { y: -60, ease: 'none', scrollTrigger: scroll });
      gsap.from(el.querySelectorAll('[data-rise]'), {
        y: 34,
        opacity: 0,
        duration: 1.1,
        delay: 0.5,
        stagger: 0.12,
        ease: 'expo.out',
      });
      gsap.from(el.querySelectorAll('[data-council] li'), {
        y: 40,
        opacity: 0,
        duration: 1,
        delay: 0.8,
        stagger: 0.07,
        ease: 'expo.out',
      });
    });
    return () => mm.revert();
  }, []);
  const studying = Boolean(company) && !newCompany;
  return (
    <section ref={ref} className="hero-surface relative overflow-hidden rounded-[18px] shadow-glow">
      <div data-scene className="absolute inset-0 origin-[70%_60%]">
        <Scene kind="atrium" className="h-full w-full opacity-20 [filter:grayscale(1)]" />
      </div>
      <div className="hero-scrim absolute inset-0" aria-hidden="true" />
      <div className="relative flex min-h-[620px] flex-col justify-between gap-12 px-6 pt-14 pb-8 md:px-12 md:pt-16">
        <div data-copy className="flex max-w-[860px] flex-col gap-5">
          <span data-rise className="text-[12px] font-medium tracking-[0.08em] text-brass uppercase">
            {studying
              ? researching
                ? 'The team is researching'
                : returning
                  ? 'Welcome back. The team’s work on'
                  : 'The team’s work on'
              : returning
                ? 'Welcome back'
                : 'Welcome to Juno'}
          </span>
          {studying ? (
            <>
              <SplitTitle
                key={title}
                text={title}
                delay={0.15}
                className="font-display text-[56px] leading-[0.98] tracking-[-0.02em] text-ink-black md:text-[96px]"
              />
              <p data-rise className="max-w-[620px] text-[20px] leading-[1.4] text-graphite md:text-[22px]">
                {researching
                  ? 'Your whole marketing team is on it. The rooms fill in as each agent finishes.'
                  : 'Your whole marketing team, working together: research, customers, content and tests, ready to present.'}
              </p>
              <div data-rise className="max-w-[640px] pt-2">
                <HeroStats onGo={onGo} />
              </div>
              <div data-rise className="flex flex-wrap items-center gap-3 pt-2">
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
                  className="inline-flex items-center gap-2 rounded-[11px] border border-ink-black/20 bg-paper-white/70 px-5 py-3 text-[15px] font-medium text-ink-black hover:bg-paper-white"
                >
                  <MessageCircle size={16} aria-hidden="true" /> Talk to the team
                </button>
              </div>
              <div data-rise className="flex flex-wrap gap-x-5 gap-y-2 text-[14px] text-smoke">
                <button type="button" onClick={() => setNewCompany(true)} className="hover:text-ink-black hover:underline">
                  Study another company or product
                </button>
                <Link to="/sources" className="hover:text-ink-black hover:underline">
                  Add your own files and links
                </Link>
                <a href="#doors" className="hover:text-ink-black hover:underline">
                  Walk the rooms
                </a>
              </div>
            </>
          ) : (
            <>
              <SplitTitle
                text="Your whole marketing team, working together."
                delay={0.2}
                className="font-display text-[44px] leading-[1.04] tracking-[-0.01em] text-ink-black md:text-[72px]"
              />
              <p data-rise className="max-w-[600px] text-[20px] leading-[1.4] text-graphite">
                Name any company or product. Juno’s team researches the market, builds the customers you can
                talk to, drafts the content and tests it, while you get on with your day.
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
            </>
          )}
        </div>
        {children}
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
      <Hero
        title={title}
        company={company}
        researching={active?.job_status === 'running'}
        onGo={enter}
      >
        <div data-council className="flex flex-col items-center gap-4">
          <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
            The council
          </span>
          <Council onGo={enter} />
        </div>
      </Hero>

      {marquee.length > 0 ? (
        <section className="-mx-4 flex flex-col gap-3 md:-mx-6">
          <span className="px-6 text-center text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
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
          <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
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
