// The team, a tap away: a floating button in the corner of every page with
// the portrait of the agent who keeps the room you are in. It opens a small
// conversation with her. On Home it is Juno, and the council first catches you
// up (lines built in code from what the project actually holds). Questions go
// to POST /api/ask with the room, so the right agent answers in her voice,
// with sources, a way to go further, and the one action her room can take.

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Loader2, Send, Sparkles, X } from 'lucide-react';
import { cn } from '../lib/cn';
import {
  onOpenTeamChat,
  useAskAgent,
  useReworkPersonas,
  type AgentAction,
} from '../lib/agentChat';
import {
  useABTests,
  useConcepts,
  useDeck,
  usePersonas,
  useStatus,
} from '../lib/queries';
import { AgentSeal } from './AgentSeal';
import { roomById, roomFor, type Room, type SceneKind } from './rooms';

interface Line {
  id: string;
  from: SceneKind | 'you';
  text: string;
  go?: SceneKind;
  sources?: { id: string; title: string; url: string | null }[];
  action?: AgentAction | null;
  /** An answer that cites none of the project's sources. */
  unsourced?: boolean;
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Home only: the council catches you up, from the project's real state. */
function useCouncilOpening(company: string | null): Line[] {
  const status = useStatus().data;
  const deck = useDeck().data;
  const people = (usePersonas('active').data ?? []).slice(0, 3);
  const concepts = useConcepts().data ?? [];
  const tests = useABTests().data ?? [];
  return useMemo(() => {
    if (!company) {
      return [
        {
          id: 'j0',
          from: 'atrium',
          text: 'Hello, I’m Juno. Name any company on the home page and the team gets to work.',
        },
      ];
    }
    const finding = deck?.slides.find((s) => s.kind === 'bullets')?.items?.[0] as
      | string
      | undefined;
    const slides = deck?.slides.length ?? 0;
    return [
      { id: 'j1', from: 'atrium', text: `Here’s where the team is on ${company}.` },
      {
        id: 'a1',
        from: 'library',
        go: 'library',
        text: slides
          ? `I’ve read ${plural(status?.evidence ?? 0, 'source')} and built a ${slides}-slide presentation.${finding ? ` The headline: ${finding}` : ''}`
          : `I’m still reading. The presentation lands when the research does.`,
      },
      {
        id: 'p1',
        from: 'agora',
        go: 'agora',
        text: people.length
          ? `${people.map((p) => p.name.split(' ')[0]).join(', ')}${(status?.personas.active ?? 0) > people.length ? ' and others' : ''} are in the square, ready to talk.`
          : `No customers in the square yet. They arrive once the research is done.`,
      },
      {
        id: 'n1',
        from: 'scriptorium',
        go: 'scriptorium',
        text: concepts.length
          ? `I’ve drafted ${plural(concepts.length, 'post')} in the customers’ own words.`
          : `Give me a customer to write for and I’ll draft posts in their words.`,
      },
      ...(tests.length
        ? [
            {
              id: 'v1',
              from: 'observatory' as const,
              go: 'observatory' as const,
              text: `${plural(tests.length, 'test')} judged on the panel so far.`,
            },
          ]
        : []),
      { id: 'j2', from: 'atrium', text: 'Ask any of us anything, or tell us where to start.' },
    ];
  }, [company, status, deck, people, concepts.length, tests.length]);
}

// What to ask each agent first.
const SUGGESTIONS: Record<SceneKind, string[]> = {
  atrium: [
    'What should I look at first?',
    'Who should we target first?',
    'What’s the biggest risk for the brand?',
  ],
  library: [
    'What are the biggest growth opportunities?',
    'Where is the evidence weakest?',
    'Summarise the competition in two lines',
  ],
  agora: [
    'Who are these customers, in short?',
    'Rework the customers around younger buyers',
    'Who would be hardest to win over?',
  ],
  scriptorium: [
    'Which post should we lead with?',
    'Make the captions more playful',
    'What do customers say most often?',
  ],
  observatory: [
    'What should I test next?',
    'Why did the winner win?',
    'Is the last test ready to ship?',
  ],
  archive: [
    'What should go to the client first?',
    'What’s missing before I present?',
    'Summarise the deck in three lines',
  ],
};

// Replace [E:id] tags with numbered markers matching the source list.
function withMarks(text: string, ids: string[]): (string | number)[] {
  return text.split(/\[E:\s*([A-Za-z0-9_]+)\]/).map((part, i) => {
    if (i % 2 === 0) return part;
    const n = ids.indexOf(part);
    return n >= 0 ? n + 1 : '';
  });
}

function ActionButton({ action, onGo }: { action: AgentAction; onGo: (to: string) => void }) {
  const rework = useReworkPersonas();
  if (action.kind === 'edit_content') {
    return (
      <button
        type="button"
        onClick={() => onGo(`/scriptorium?nora=${encodeURIComponent(action.angle)}#nora`)}
        className="inline-flex w-fit items-center gap-1.5 rounded-[9px] bg-ink-black px-3 py-1.5 text-[12px] font-medium text-paper-white hover:opacity-90"
      >
        <Sparkles size={12} aria-hidden="true" /> Edit with Nora: {action.angle}
      </button>
    );
  }
  const done = rework.data === 'started';
  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        disabled={rework.isPending || done}
        onClick={() =>
          rework.mutate(action.angle, {
            onSuccess: (result) => {
              if (result === 'unavailable') onGo(`/personas?angle=${encodeURIComponent(action.angle)}`);
            },
          })
        }
        className="inline-flex w-fit items-center gap-1.5 rounded-[9px] bg-ink-black px-3 py-1.5 text-[12px] font-medium text-paper-white hover:opacity-90 disabled:opacity-50"
      >
        {rework.isPending ? (
          <Loader2 size={12} className="animate-spin" aria-hidden="true" />
        ) : (
          <Sparkles size={12} aria-hidden="true" />
        )}
        {done ? 'Reworking the customers…' : `Rework the customers around “${action.angle}”`}
      </button>
      {rework.error ? <span className="text-[12px] text-smoke">{rework.error.message}</span> : null}
      {!done ? <span className="text-[11px] text-smoke">Uses AI credits.</span> : null}
    </div>
  );
}

function Bubble({ line, onGo }: { line: Line; onGo: (to: string) => void }) {
  if (line.from === 'you') {
    return (
      <li className="room-enter flex justify-end">
        <p className="max-w-[85%] rounded-[14px] rounded-br-[4px] bg-ink-black px-3.5 py-2 text-[14px] text-paper-white">
          {line.text}
        </p>
      </li>
    );
  }
  const room = roomById(line.from);
  const target = line.go ? roomById(line.go) : undefined;
  const ids = line.sources?.map((s) => s.id) ?? [];
  return (
    <li className="room-enter flex items-start gap-2">
      {room ? <AgentSeal room={room} size={28} className="mt-0.5 shrink-0" /> : null}
      <div className="flex max-w-[88%] flex-col gap-1">
        <span className="text-[11px] font-semibold text-ink-black">
          {room?.agent} <span className="font-normal text-smoke">· {room?.label}</span>
        </span>
        <div className="rounded-[14px] rounded-tl-[4px] bg-ash-mist px-3.5 py-2 text-[14px] leading-[1.45] text-graphite">
          {withMarks(line.text, ids).map((part, i) =>
            typeof part === 'number' ? (
              <sup key={i} className="ml-0.5 text-[10px] font-semibold text-brass">
                {part}
              </sup>
            ) : (
              <span key={i}>{part}</span>
            ),
          )}
          {line.sources?.length ? (
            <ol className="mt-2 flex flex-col gap-0.5 border-t border-gilt pt-1.5 text-[11px] text-smoke">
              {line.sources.map((s, i) => (
                <li key={s.id}>
                  {i + 1}.{' '}
                  {s.url ? (
                    <a href={s.url} target="_blank" rel="noreferrer" className="hover:text-ink-black hover:underline">
                      {s.title}
                    </a>
                  ) : (
                    s.title
                  )}
                </li>
              ))}
            </ol>
          ) : null}
          {line.unsourced ? (
            <p className="mt-2 border-t border-gilt pt-1.5 text-[11px] italic text-smoke">
              Not from your sources: this is the agent's own judgement, so check it before using it.
            </p>
          ) : null}
        </div>
        {line.action ? <ActionButton action={line.action} onGo={onGo} /> : null}
        {target ? (
          <button
            type="button"
            onClick={() => onGo(target.links[0].to)}
            className="group inline-flex w-fit items-center gap-1 text-[12px] font-medium text-smoke hover:text-ink-black"
          >
            Go to {target.label.toLowerCase()}
            <ArrowRight size={12} className="transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
          </button>
        ) : null}
      </div>
    </li>
  );
}

function greetingFor(room: Room): Line {
  return { id: `g-${room.id}`, from: room.id, text: room.greeting };
}

/** Mount once at the app root. */
export function PopChat() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const room = roomFor(pathname);
  const status = useStatus().data;
  const company = status?.company ? status.company.split(':')[0].trim() : null;
  const opening = useCouncilOpening(company);
  const ask = useAskAgent();
  const [open, setOpen] = useState(false);
  // One thread per room, kept while the app is open.
  const [threads, setThreads] = useState<Partial<Record<SceneKind, Line[]>>>({});
  const [shown, setShown] = useState(0);
  const [draft, setDraft] = useState('');
  const list = useRef<HTMLUListElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => onOpenTeamChat(() => setOpen(true)), []);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    input.current?.focus();
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  const isHome = room.id === 'atrium';
  const intro = isHome ? opening : [greetingFor(room)];
  const extra = threads[room.id] ?? [];

  // On Home, reveal the council's catch-up like a live conversation.
  useEffect(() => {
    if (!open || !isHome) return undefined;
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce || extra.length) {
      setShown(intro.length);
      return undefined;
    }
    if (shown >= intro.length) return undefined;
    const timer = window.setTimeout(() => setShown((n) => n + 1), shown === 0 ? 250 : 800);
    return () => window.clearTimeout(timer);
  }, [open, isHome, shown, intro.length, extra.length]);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: 'smooth' });
  }, [shown, extra.length, ask.isPending, open]);

  function push(target: SceneKind, line: Line) {
    setThreads((all) => ({ ...all, [target]: [...(all[target] ?? []), line] }));
  }

  function send(text: string) {
    const question = text.trim();
    if (!question || ask.isPending) return;
    const here = room.id;
    setShown(intro.length);
    push(here, { id: `u${Date.now()}`, from: 'you', text: question });
    setDraft('');
    ask.mutate(
      { question, room: here },
      {
        onSuccess: (answer) =>
          push(here, {
            id: `r${Date.now()}`,
            from: answer.agent ?? here,
            text: answer.answer,
            go: answer.room && answer.room !== here ? answer.room : undefined,
            sources: answer.sources,
            action: answer.action,
            unsourced: !answer.sources.length,
          }),
        onError: (error) =>
          push(here, {
            id: `e${Date.now()}`,
            from: here,
            text: `Sorry, I couldn’t answer that: ${error.message}`,
          }),
      },
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }

  function go(to: string) {
    navigate(to);
  }

  const visible = isHome ? intro.slice(0, shown) : intro;
  const typing = isHome && open && shown < intro.length;
  const nextSpeaker = typing ? roomById(intro[shown]?.from as SceneKind) : undefined;
  const who = room.id === 'agora' ? 'the Agora' : room.agent;

  return (
    <>
      {open ? (
        <section
          role="dialog"
          aria-label={`Talk to ${who}`}
          className={cn(
            'room-enter fixed z-50 flex flex-col overflow-hidden bg-paper-white shadow-[0_24px_60px_-20px_rgba(13,29,54,0.45),0_0_0_1px_rgba(13,29,54,0.08)]',
            'inset-x-3 bottom-3 max-h-[78vh] rounded-[18px]',
            'sm:inset-x-auto sm:right-5 sm:bottom-24 sm:w-[390px] sm:max-h-[min(640px,calc(100vh-140px))]',
          )}
        >
          <header className="flex items-center gap-3 border-b border-gilt px-4 py-3">
            <AgentSeal room={room} size={36} />
            <div className="flex min-w-0 flex-1 flex-col">
              <span className="text-[14px] font-semibold text-ink-black">
                {isHome ? 'The team' : room.agent}
              </span>
              <span className="text-[12px] text-smoke">
                {isHome ? (company ? `On ${company}` : 'Juno and the agents') : `${room.role} · ${room.label}`}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close"
              className="flex h-8 w-8 items-center justify-center rounded-full text-smoke hover:bg-ash-mist hover:text-ink-black"
            >
              <X size={16} aria-hidden="true" />
            </button>
          </header>
          <ul ref={list} className="flex min-h-[220px] flex-1 flex-col gap-3 overflow-y-auto px-4 py-4" aria-live="polite">
            {visible.map((line) => (
              <Bubble key={line.id} line={line} onGo={go} />
            ))}
            {extra.map((line) => (
              <Bubble key={line.id} line={line} onGo={go} />
            ))}
            {typing || ask.isPending ? (
              <li className="flex items-center gap-2 text-[12px] text-smoke">
                <Loader2 size={12} className="animate-spin" aria-hidden="true" />
                {ask.isPending ? `${who} is thinking…` : `${nextSpeaker?.agent ?? 'Someone'} is typing…`}
              </li>
            ) : null}
          </ul>
          {!extra.length && company ? (
            <div className="flex flex-wrap gap-1.5 px-4 pb-2">
              {SUGGESTIONS[room.id].map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => send(q)}
                  className="rounded-[9px] bg-ash-mist px-2.5 py-1 text-left text-[12px] text-graphite hover:text-ink-black"
                >
                  {q}
                </button>
              ))}
            </div>
          ) : null}
          <form onSubmit={submit} className="flex items-center gap-2 border-t border-gilt px-3 py-2">
            <input
              ref={input}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={company ? `Message ${who}…` : 'Start a company on the home page first'}
              disabled={!company}
              aria-label={`Message ${who}`}
              maxLength={600}
              className="min-w-0 flex-1 bg-transparent py-2 text-[14px] text-ink-black outline-none placeholder:text-smoke disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={!draft.trim() || ask.isPending}
              aria-label="Send"
              className="flex h-9 w-9 items-center justify-center rounded-[9px] bg-ink-black text-paper-white disabled:opacity-30"
            >
              <Send size={14} aria-hidden="true" />
            </button>
          </form>
          <p className="px-4 pb-2 text-[10px] text-smoke">Each message uses a little AI credit.</p>
        </section>
      ) : null}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? 'Close the chat' : `Talk to ${who}`}
        aria-expanded={open}
        className={cn(
          'group fixed right-4 bottom-4 z-50 flex items-center gap-2 rounded-full bg-paper-white p-1.5 sm:right-5 sm:bottom-5 sm:pl-4',
          'shadow-[0_12px_32px_-12px_rgba(13,29,54,0.5),0_0_0_1px_rgba(13,29,54,0.08)] transition-transform hover:-translate-y-0.5',
          open && 'max-sm:hidden',
        )}
      >
        <span className="text-[13px] font-medium whitespace-nowrap text-ink-black max-sm:sr-only">
          {open ? 'Close' : isHome ? 'Talk to the team' : `Ask ${who}`}
        </span>
        <AgentSeal room={room} size={40} />
      </button>
    </>
  );
}
