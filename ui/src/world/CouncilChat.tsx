// The council at work: the agents talk to each other about the project, built
// in code from what the project actually holds, and then you join in. Your
// questions go to Juno (POST /api/ask); the agent whose room fits the answer
// replies, with sources and a way to go there.

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { ArrowRight, Loader2, Send } from 'lucide-react';
import { cn } from '../lib/cn';
import {
  useABTests,
  useAskJuno,
  useConcepts,
  useDeck,
  useLanguage,
  usePersonas,
  useStatus,
} from '../lib/queries';
import { AgentSeal } from './AgentSeal';
import { roomById, type Room, type SceneKind } from './rooms';

interface Line {
  id: string;
  from: SceneKind | 'you';
  text: string;
  go?: SceneKind;
  sources?: { id: string; title: string; url: string | null }[];
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** The opening exchange, from the project's real state. */
function useOpening(company: string): Line[] {
  const status = useStatus().data;
  const deck = useDeck().data;
  const people = (usePersonas('active').data ?? []).slice(0, 3);
  const concepts = useConcepts().data ?? [];
  const phrases = useLanguage().data ?? [];
  const tests = useABTests().data ?? [];
  return useMemo(() => {
    const finding = deck?.slides.find((s) => s.title === 'What we found')?.items?.[0] as
      | string
      | undefined;
    const slides = deck?.slides.length ?? 0;
    const lines: Line[] = [
      { id: 'j1', from: 'atrium', text: `Morning, everyone. Where are we on ${company}?` },
      {
        id: 'a1',
        from: 'library',
        go: 'library',
        text: slides
          ? `I've read ${plural(status?.evidence ?? 0, 'source')} and built a ${slides}-slide presentation.${finding ? ` The headline: ${finding}` : ''}`
          : `I'm still reading. The presentation will be ready when the research lands.`,
      },
      {
        id: 'p1',
        from: 'agora',
        go: 'agora',
        text: people.length
          ? `${people.map((p) => p.name.split(' ')[0]).join(', ')}${(status?.personas.active ?? 0) > people.length ? ' and others' : ''} are in the square. You can ask one of them, or a few at once.`
          : `No customers in the square yet. They arrive once the research is done.`,
      },
      {
        id: 'n1',
        from: 'scriptorium',
        go: 'scriptorium',
        text: concepts.length
          ? `I've drafted ${plural(concepts.length, 'Instagram idea')} from ${plural(phrases.length, 'thing')} customers actually said.`
          : `Give me a customer to write for and I'll draft Instagram ideas in their own words.`,
      },
      {
        id: 'v1',
        from: 'observatory',
        go: 'observatory',
        text: tests.length
          ? `I've judged ${plural(tests.length, 'test')} on the panel. Bring me the next two lines you can't choose between.`
          : `Bring me two lines you can't choose between and I'll tell you which the panel prefers.`,
      },
      {
        id: 'c1',
        from: 'archive',
        go: 'archive',
        text: slides
          ? `The deck and documents are bound and ready to download for the client.`
          : `I'll bind the deck and documents as soon as Athena is done.`,
      },
      { id: 'j2', from: 'atrium', text: `Over to you. Ask any of us anything, or tell us where to start.` },
    ];
    return lines;
  }, [company, status, deck, people, concepts.length, phrases.length, tests.length]);
}

// Replace [E:id] tags with numbered markers matching the source list.
function withMarks(text: string, ids: string[]): (string | number)[] {
  return text.split(/\[E:\s*([A-Za-z0-9_]+)\]/).map((part, i) => {
    if (i % 2 === 0) return part;
    const n = ids.indexOf(part);
    return n >= 0 ? n + 1 : '';
  });
}

function Bubble({ line, onGo }: { line: Line; onGo: (room: Room) => void }) {
  if (line.from === 'you') {
    return (
      <li className="room-enter flex justify-end">
        <p className="max-w-[85%] rounded-[14px] rounded-br-[4px] bg-ink-black px-4 py-2.5 text-[15px] text-paper-white">
          {line.text}
        </p>
      </li>
    );
  }
  const room = roomById(line.from);
  const target = line.go ? roomById(line.go) : undefined;
  const ids = line.sources?.map((s) => s.id) ?? [];
  return (
    <li className="room-enter flex items-start gap-2.5">
      {room ? <AgentSeal room={room} size={34} className="mt-0.5 shrink-0" /> : null}
      <div className="flex max-w-[88%] flex-col gap-1">
        <span className="text-[12px] font-semibold text-ink-black">
          {room?.agent} <span className="font-normal text-smoke">· {room?.label}</span>
        </span>
        <div className="rounded-[14px] rounded-tl-[4px] bg-paper-white px-4 py-2.5 text-[15px] leading-[1.45] text-graphite shadow-hairline">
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
            <ol className="mt-2 flex flex-col gap-0.5 border-t border-gilt pt-1.5 text-[12px] text-smoke">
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
        </div>
        {target ? (
          <button
            type="button"
            onClick={() => onGo(target)}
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

const SUGGESTIONS = [
  'What do customers complain about most?',
  'Who should we target first?',
  'What should the Instagram campaign lead with?',
];

/** The team's conversation, revealed one line at a time, then yours. */
export function CouncilChat({ company, onGo }: { company: string; onGo: (room: Room) => void }) {
  const opening = useOpening(company);
  const ask = useAskJuno();
  const [shown, setShown] = useState(0);
  const [extra, setExtra] = useState<Line[]>([]);
  const [draft, setDraft] = useState('');
  const list = useRef<HTMLUListElement>(null);

  // Reveal the opening exchange like a live conversation.
  useEffect(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce) {
      setShown(opening.length);
      return undefined;
    }
    if (shown >= opening.length) return undefined;
    const timer = window.setTimeout(() => setShown((n) => n + 1), shown === 0 ? 400 : 1100);
    return () => window.clearTimeout(timer);
  }, [shown, opening.length]);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: 'smooth' });
  }, [shown, extra.length, ask.isPending]);

  function send(text: string) {
    const question = text.trim();
    if (!question || ask.isPending) return;
    setShown(opening.length);
    setExtra((lines) => [...lines, { id: `u${lines.length}`, from: 'you', text: question }]);
    setDraft('');
    ask.mutate(question, {
      onSuccess: (answer) =>
        setExtra((lines) => [
          ...lines,
          {
            id: `r${lines.length}`,
            from: answer.room ?? 'atrium',
            text: answer.answer,
            go: answer.room ?? undefined,
            sources: answer.sources,
          },
        ]),
      onError: (error) =>
        setExtra((lines) => [
          ...lines,
          { id: `e${lines.length}`, from: 'atrium', text: `Sorry, I couldn't answer that: ${error.message}` },
        ]),
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }

  const typing = shown < opening.length;
  const nextSpeaker = typing ? roomById(opening[shown].from as SceneKind) : undefined;

  return (
    <div className="flex w-full flex-col overflow-hidden rounded-[16px] bg-ash-mist/80 shadow-glow backdrop-blur-sm">
      <div className="flex items-center justify-between border-b border-gilt px-4 py-2.5">
        <span className="text-[13px] font-semibold text-ink-black">The team, on {company}</span>
        <span className="flex items-center gap-1.5 text-[12px] text-smoke">
          <span className="h-2 w-2 rounded-full bg-[#3fae6a]" aria-hidden="true" /> live
        </span>
      </div>
      <ul ref={list} className="flex max-h-[380px] min-h-[300px] flex-col gap-3 overflow-y-auto px-4 py-4" aria-live="polite">
        {opening.slice(0, shown).map((line) => (
          <Bubble key={line.id} line={line} onGo={onGo} />
        ))}
        {extra.map((line) => (
          <Bubble key={line.id} line={line} onGo={onGo} />
        ))}
        {typing || ask.isPending ? (
          <li className="flex items-center gap-2 text-[13px] text-smoke">
            {ask.isPending ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : null}
            {ask.isPending ? 'Juno is asking the team…' : `${nextSpeaker?.agent ?? 'Someone'} is typing…`}
          </li>
        ) : null}
      </ul>
      {!extra.length ? (
        <div className="flex flex-wrap gap-1.5 px-4 pb-2">
          {SUGGESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => send(q)}
              className="rounded-[9px] bg-paper-white px-2.5 py-1 text-[13px] text-graphite shadow-hairline hover:text-ink-black"
            >
              {q}
            </button>
          ))}
        </div>
      ) : null}
      <form onSubmit={submit} className="flex items-center gap-2 border-t border-gilt bg-paper-white px-3 py-2">
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Join the conversation…"
          aria-label="Ask the team a question"
          maxLength={600}
          className="min-w-0 flex-1 bg-transparent py-2 text-[15px] text-ink-black outline-none placeholder:text-smoke"
        />
        <button
          type="submit"
          disabled={!draft.trim() || ask.isPending}
          aria-label="Send"
          className={cn(
            'flex h-9 w-9 items-center justify-center rounded-[9px] bg-ink-black text-paper-white disabled:opacity-30',
          )}
        >
          <Send size={15} aria-hidden="true" />
        </button>
      </form>
      <p className="bg-paper-white px-4 pb-2 text-[11px] text-smoke">Each question uses a little AI credit.</p>
    </div>
  );
}
