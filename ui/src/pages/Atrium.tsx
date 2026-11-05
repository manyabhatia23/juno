import { useState, type CSSProperties, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowDown, DoorOpen, Sparkles } from 'lucide-react';
import { PageShell, PillButton } from '../components/ui';
import { cn } from '../lib/cn';
import {
  useABTests,
  useConcepts,
  useDeliverables,
  useLanguage,
  useStatus,
} from '../lib/queries';
import { AgentSeal } from '../world/AgentSeal';
import { setGuide, useGuide } from '../world/guide';
import { Oracle } from '../world/Oracle';
import { roomById, ROOMS, type Room, type SceneKind } from '../world/rooms';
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
        isGuide && 'shadow-[0_0_0_2px_#c9a25c,0_0_40px_-6px_rgba(201,162,92,0.9)]',
        leaving && 'door-through z-30',
      )}
    >
      <div className="arch relative m-2 h-48 overflow-hidden">
        <Scene
          kind={room.id}
          className="absolute inset-0 h-full w-full transition-transform duration-700 group-hover:scale-110"
        />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,transparent_45%,rgba(28,17,8,0.55))]" />
        <span className="absolute bottom-3 left-1/2 flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-paper-white/90 px-3 py-1 font-display text-[10px] tracking-[0.16em] text-ink-black uppercase opacity-0 transition-opacity group-hover:opacity-100">
          <DoorOpen size={12} aria-hidden="true" /> Enter
        </span>
      </div>
      <div className="-mt-9 flex justify-center">
        <AgentSeal room={room} size={58} />
      </div>
      <div className="flex flex-1 flex-col items-center gap-2 px-6 pt-3 pb-7 text-center">
        <span className="font-display text-[10px] tracking-[0.22em] text-smoke uppercase">
          {room.agent} · {room.role}
          {isGuide ? ' · your guide' : ''}
        </span>
        <h3 className="font-display text-[21px] leading-[1.15] tracking-[0.03em] text-ink-black">
          {room.name}
        </h3>
        <div className="gilt-rule w-16" aria-hidden="true" />
        <p className="text-[17px] leading-[1.35] text-graphite">{room.purpose}</p>
        <span className="mt-auto pt-2 text-[15px] italic text-signal-blue">
          {room.awake ? (note ?? ' ') : 'Still being built'}
        </span>
      </div>
    </button>
  );
}

function Council({ guide }: { guide: SceneKind | null }) {
  return (
    <ul className="flex flex-wrap items-end justify-center gap-4 md:gap-6">
      {ROOMS.map((room, i) => (
        <li key={room.id} className="flex flex-col items-center gap-1.5">
          {/* Stagger the bob so the council breathes rather than marches. */}
          <span className="agent-float" style={{ animationDelay: `${i * 0.4}s` }}>
            <AgentSeal room={room} size={room.id === guide ? 58 : 48} />
          </span>
          <span className="font-display text-[11px] tracking-[0.16em] text-paper-white uppercase">
            {room.agent}
          </span>
          <span className="text-[13px] italic text-paper-white/75">
            {room.awake ? room.role : 'asleep'}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Hero({ title, onSeek, children }: { title: string; onSeek: () => void; children: ReactNode }) {
  return (
    <section className="relative overflow-hidden rounded-[30px] shadow-glow">
      <Scene kind="atrium" className="absolute inset-0 h-full w-full" />
      <div
        className="absolute inset-0 bg-[linear-gradient(180deg,rgba(28,17,8,0.05)_0%,rgba(28,17,8,0.15)_40%,rgba(28,17,8,0.78)_100%)]"
        aria-hidden="true"
      />
      <div className="relative flex min-h-[620px] flex-col justify-between gap-10 px-6 pt-14 pb-8 md:px-12">
        <div className="flex max-w-[640px] flex-col gap-4">
          <span className="font-display text-[12px] tracking-[0.3em] text-ink-black/70 uppercase">
            Welcome to the Agora
          </span>
          <h1 className="font-display text-[44px] leading-[1.02] tracking-[0.04em] text-ink-black md:text-[64px]">
            {title}
          </h1>
          <p className="max-w-[520px] text-[21px] italic leading-[1.35] text-ink-black/80">
            Six agents keep six rooms. Walk through, meet your customers, and test an idea
            before you spend on it.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <PillButton variant="primary" onClick={onSeek}>
              <Sparkles size={14} aria-hidden="true" /> Seek your guide
            </PillButton>
            <a
              href="#doors"
              className="inline-flex items-center gap-2 rounded-[50px] border-[1.5px] border-ink-black/70 px-6 py-3 font-display text-[12px] tracking-[0.12em] text-ink-black uppercase hover:bg-paper-white/40"
            >
              Walk the rooms <ArrowDown size={14} aria-hidden="true" />
            </a>
          </div>
        </div>
        {children}
      </div>
    </section>
  );
}

export default function Atrium() {
  const navigate = useNavigate();
  const status = useStatus().data;
  const notes = useDoorNotes();
  const guideId = useGuide();
  const guide = roomById(guideId);
  const [oracleOpen, setOracleOpen] = useState(false);
  const [leaving, setLeaving] = useState<SceneKind | null>(null);

  const company = status?.company ?? null;
  const colonAt = company ? company.indexOf(':') : -1;
  const title = company ? (colonAt > 0 ? company.slice(0, colonAt).trim() : company) : 'The Agora';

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
      <Hero title={title} onSeek={() => setOracleOpen(true)}>
        <div className="flex flex-col items-center gap-4">
          <span className="font-display text-[11px] tracking-[0.3em] text-paper-white/80 uppercase">
            The council
          </span>
          <Council guide={guideId} />
        </div>
      </Hero>

      {guide ? (
        <section className="flex flex-col items-center gap-3 text-center">
          <AgentSeal room={guide} size={52} />
          <p className="max-w-[560px] text-[19px] italic text-graphite">
            {guide.agent} is your guide. “{guide.greeting}”
          </p>
          <div className="flex gap-3">
            <PillButton variant="primary" onClick={() => enter(guide)}>
              Go to {guide.name}
            </PillButton>
            <PillButton variant="ghost" onClick={() => setGuide(null)}>
              Forget my guide
            </PillButton>
          </div>
        </section>
      ) : null}

      <section id="doors" className="flex scroll-mt-24 flex-col gap-8">
        <div className="flex flex-col items-center gap-3 text-center">
          <span className="font-display text-[12px] tracking-[0.3em] text-smoke uppercase">
            Choose a door
          </span>
          <h2 className="font-display text-[34px] tracking-[0.04em] text-ink-black">The rooms</h2>
          <div className="gilt-rule w-24" aria-hidden="true" />
        </div>
        <div className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
          {ROOMS.map((room, i) => (
            <Door
              key={room.id}
              room={room}
              index={i}
              note={notes[room.id]}
              isGuide={room.id === guideId}
              leaving={leaving === room.id}
              onEnter={() => enter(room)}
            />
          ))}
        </div>
      </section>

      {leaving ? (
        <div className="veil pointer-events-none fixed inset-0 z-40 bg-paper-white" aria-hidden="true" />
      ) : null}
      {oracleOpen ? (
        <Oracle
          onClose={() => setOracleOpen(false)}
          onGo={(room) => {
            setOracleOpen(false);
            enter(room);
          }}
        />
      ) : null}
    </PageShell>
  );
}
