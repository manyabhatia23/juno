// The team, a tap away: a floating button in the corner of every page with
// the portrait of the agent who keeps the room you are in. On Home it is the
// team's group chat: type @ to mention an agent and give them a job. Questions
// go to POST /api/ask, so the right agent answers in her voice with sources.
// Jobs ask once before spending credits, carry on while you move around the
// app, update that agent's page, and end with a message and a ting.

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Loader2, Send, Sparkles, X } from 'lucide-react';
import { cn } from '../lib/cn';
import { useQueryClient } from '@tanstack/react-query';
import {
  onOpenTeamChat,
  useAskAgent,
  useReworkPersonas,
  type AgentAction,
} from '../lib/agentChat';
import {
  AGENT_NAMES,
  askLine,
  doneLine,
  lastAnswer,
  parseTask,
  splitMentions,
  startTask,
  ting,
  waitForJob,
  type Task,
} from '../lib/teamTasks';
import { useStatus } from '../lib/queries';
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
  /** A job the agent has offered to do, and how far it has got. */
  task?: Task;
  said?: string;
  taskState?: 'ask' | 'running' | 'done' | 'failed' | 'declined';
  jobId?: string | null;
}

/**
 * Home: one short greeting from Juno, not the whole team at once. Answers
 * still come from whichever agent knows best.
 */
function useCouncilOpening(company: string | null): Line[] {
  return useMemo(
    () => [
      {
        id: 'j1',
        from: 'atrium' as const,
        text: company
          ? `Tag anyone with @ to hand them a job, like “@Nora write 3 post ideas”. They’ll ping you here when it’s done.`
          : 'Hi, I’m Juno. Name any company or product on the home page and the team gets to work.',
      },
    ],
    [company],
  );
}

// What to ask each agent first.
const SUGGESTIONS: Record<SceneKind, string[]> = {
  atrium: [
    '@Nora write 3 post ideas',
    '@Athena what’s the biggest risk?',
    '@Agora who would be hardest to win over?',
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

/** Your words, with @mentions picked out. */
function withMentions(text: string) {
  const names = AGENT_NAMES.map((a) => a.name).join('|');
  return text.split(new RegExp(`(@(?:${names})\\b)`, 'i')).map((part, i) =>
    i % 2 ? (
      <span key={i} className="font-semibold underline decoration-paper-white/50 underline-offset-2">
        {part}
      </span>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

function TaskControls({ line, onAnswer }: { line: Line; onAnswer: (line: Line, yes: boolean) => void }) {
  if (line.taskState === 'ask') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => onAnswer(line, true)} className="rounded-[9px] bg-ink-black px-3 py-1.5 text-[12px] font-medium text-paper-white hover:opacity-90">
          Go ahead
        </button>
        <button type="button" onClick={() => onAnswer(line, false)} className="rounded-[9px] px-3 py-1.5 text-[12px] font-medium text-graphite ring-1 ring-ink-black/15 hover:text-ink-black">
          Not now
        </button>
        <span className="text-[11px] text-smoke">Uses AI credits.</span>
      </div>
    );
  }
  if (line.taskState === 'running') {
    return (
      <span className="inline-flex items-center gap-1.5 text-[12px] text-smoke">
        <Loader2 size={12} className="animate-spin" aria-hidden="true" /> Working on it. You can keep using the app.
      </span>
    );
  }
  return null;
}

function Bubble({ line, onGo, onAnswer }: { line: Line; onGo: (to: string) => void; onAnswer: (line: Line, yes: boolean) => void }) {
  if (line.from === 'you') {
    return (
      <li className="room-enter flex justify-end">
        <p className="max-w-[85%] rounded-[14px] rounded-br-[4px] bg-ink-black px-3.5 py-2 text-[14px] text-paper-white">
          {withMentions(line.text)}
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
        {line.task ? <TaskControls line={line} onAnswer={onAnswer} /> : null}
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
  const client = useQueryClient();
  const [thinking, setThinking] = useState<SceneKind | null>(null);
  // Finished jobs while the chat was closed, and the note that pops up for them.
  const [unread, setUnread] = useState(0);
  const [ping, setPing] = useState<{ from: SceneKind; text: string; to?: string } | null>(null);
  const [menuAt, setMenuAt] = useState(0);
  const openNow = useRef(open);
  openNow.current = open;
  const watching = useRef(new Set<string>());

  // Each company has its own conversation, kept across reloads, so a job
  // started before a refresh still reports back.
  const storeKey = company ? `agora.chat.${company}` : null;
  const loadedFor = useRef<string | null>(null);
  useEffect(() => {
    if (!storeKey || loadedFor.current === storeKey) return;
    loadedFor.current = storeKey;
    try {
      const saved = window.localStorage.getItem(storeKey);
      setThreads(saved ? (JSON.parse(saved) as typeof threads) : {});
    } catch {
      setThreads({});
    }
  }, [storeKey]);
  useEffect(() => {
    if (!storeKey || loadedFor.current !== storeKey) return;
    try {
      window.localStorage.setItem(storeKey, JSON.stringify(threads));
    } catch {
      // Only a convenience: the conversation just won't be remembered.
    }
  }, [threads, storeKey]);

  useEffect(() => onOpenTeamChat(() => setOpen(true)), []);
  useEffect(() => {
    if (open) setUnread(0);
  }, [open]);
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
  const typedMention = /(?:^|\s)@(\w*)$/.exec(draft);
  const mentionOptions = isHome && typedMention
    ? AGENT_NAMES.filter((a) => a.name.toLowerCase().startsWith(typedMention[1].toLowerCase()))
    : [];

  function pickMention(name: string) {
    setDraft((now) => now.replace(/@\w*$/, `@${name} `));
    setMenuAt(0);
    input.current?.focus();
  }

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
  }, [shown, extra.length, thinking, open]);

  function push(target: SceneKind, line: Line) {
    setThreads((all) => ({ ...all, [target]: [...(all[target] ?? []), line] }));
  }

  function updateLine(where: SceneKind, id: string, change: Partial<Line>) {
    setThreads((all) => ({
      ...all,
      [where]: (all[where] ?? []).map((line) => (line.id === id ? { ...line, ...change } : line)),
    }));
  }

  /** A job ended: say so in the chat, refresh every page, and go ting. */
  function finishTask(where: SceneKind, line: Line, failure?: string) {
    const agent = line.from as SceneKind;
    updateLine(where, line.id, { taskState: failure ? 'failed' : 'done' });
    const task = line.task as Task;
    const text = failure ? `That didn’t work: ${failure}` : task.kind === 'lookup' && lastAnswer ? lastAnswer : doneLine(task);
    push(where, { id: `d${Date.now()}`, from: agent, text, go: failure || agent === 'atrium' ? undefined : (agent as SceneKind) });
    void client.invalidateQueries();
    ting();
    if (!openNow.current) setUnread((n) => n + 1);
    const target = agent === 'atrium' ? undefined : roomById(agent)?.links[0].to;
    setPing({ from: agent, text, to: target });
    window.setTimeout(() => setPing(null), 7000);
  }

  function watchJob(where: SceneKind, line: Line, jobId: string) {
    if (watching.current.has(jobId)) return;
    watching.current.add(jobId);
    waitForJob(jobId).then(
      () => finishTask(where, line),
      (error: Error) => finishTask(where, line, error.message),
    );
  }

  // After a reload, pick the running jobs back up.
  useEffect(() => {
    for (const [where, lines] of Object.entries(threads) as [SceneKind, Line[]][]) {
      for (const line of lines) {
        if (line.taskState === 'running' && line.jobId) watchJob(where, line, line.jobId);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threads]);

  function answerTask(line: Line, yes: boolean) {
    const where = room.id;
    if (!yes) {
      updateLine(where, line.id, { taskState: 'declined' });
      return;
    }
    updateLine(where, line.id, { taskState: 'running' });
    startTask(line.task as Task, line.said ?? '', line.from as SceneKind).then(
      (jobId) => {
        if (jobId) {
          updateLine(where, line.id, { jobId });
          watchJob(where, line, jobId);
        } else {
          finishTask(where, line);
        }
      },
      (error: Error) => finishTask(where, line, error.message),
    );
  }

  async function send(text: string) {
    const said = text.trim();
    if (!said || thinking) return;
    const here = room.id;
    setShown(intro.length);
    push(here, { id: `u${Date.now()}`, from: 'you', text: said });
    setDraft('');
    let turn = 0;
    for (const message of splitMentions(said)) {
      turn += 1;
      const agent = message.room ?? here;
      const task = parseTask(agent, message.text);
      if (task) {
        push(here, {
          id: `t${Date.now()}-${turn}`,
          from: agent,
          text: `${askLine(task)} Shall I go ahead?`,
          task,
          said: message.text,
          taskState: 'ask',
        });
        continue;
      }
      setThinking(agent);
      try {
        const answer = await ask.mutateAsync({ question: message.text, room: agent });
        push(here, {
          id: `r${Date.now()}-${turn}`,
          from: answer.agent ?? agent,
          text: answer.answer,
          go: answer.room && answer.room !== here ? answer.room : undefined,
          sources: answer.sources,
          action: answer.action,
          unsourced: !answer.sources.length,
        });
      } catch (error) {
        push(here, {
          id: `e${Date.now()}-${turn}`,
          from: agent,
          text: `Sorry, I couldn’t answer that: ${(error as Error).message}`,
        });
      }
    }
    setThinking(null);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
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
                {isHome ? 'The Group Chat' : room.agent}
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
              <Bubble key={line.id} line={line} onGo={go} onAnswer={answerTask} />
            ))}
            {extra.map((line) => (
              <Bubble key={line.id} line={line} onGo={go} onAnswer={answerTask} />
            ))}
            {typing || thinking ? (
              <li className="flex items-center gap-2 text-[12px] text-smoke">
                <Loader2 size={12} className="animate-spin" aria-hidden="true" />
                {thinking ? `${roomById(thinking)?.agent ?? who} is thinking…` : `${nextSpeaker?.agent ?? 'Someone'} is typing…`}
              </li>
            ) : null}
          </ul>
          {!extra.length && company ? (
            <div className="flex flex-wrap gap-1.5 px-4 pb-2">
              {SUGGESTIONS[room.id].map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => void send(q)}
                  className="rounded-[9px] bg-ash-mist px-2.5 py-1 text-left text-[12px] text-graphite hover:text-ink-black"
                >
                  {q}
                </button>
              ))}
            </div>
          ) : null}
          {mentionOptions.length ? (
            <ul role="listbox" aria-label="Mention someone" className="flex flex-col border-t border-gilt py-1">
              {mentionOptions.map((agent, i) => {
                const seal = roomById(agent.room);
                return (
                  <li key={agent.name} role="option" aria-selected={i === menuAt}>
                    <button
                      type="button"
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => pickMention(agent.name)}
                      className={cn('flex w-full items-center gap-2.5 px-3 py-1.5 text-left', i === menuAt ? 'bg-ash-mist' : 'hover:bg-ash-mist')}
                    >
                      {seal ? <AgentSeal room={seal} size={26} className="shrink-0" /> : null}
                      <span className="text-[13px] font-semibold text-ink-black">{agent.name}</span>
                      <span className="truncate text-[12px] text-smoke">{agent.does}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : null}
          <form onSubmit={submit} className="flex items-center gap-2 border-t border-gilt px-3 py-2">
            <input
              ref={input}
              value={draft}
              onChange={(event) => {
                setDraft(event.target.value);
                setMenuAt(0);
              }}
              onKeyDown={(event) => {
                if (!mentionOptions.length) return;
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                  event.preventDefault();
                  const step = event.key === 'ArrowDown' ? 1 : -1;
                  setMenuAt((at) => (at + step + mentionOptions.length) % mentionOptions.length);
                } else if (event.key === 'Enter' || event.key === 'Tab') {
                  event.preventDefault();
                  pickMention(mentionOptions[Math.min(menuAt, mentionOptions.length - 1)].name);
                }
              }}
              placeholder={company ? (isHome ? 'Message the team. Type @ to mention someone' : `Message ${who}…`) : 'Start a company on the home page first'}
              disabled={!company}
              aria-label={`Message ${who}`}
              maxLength={600}
              className="min-w-0 flex-1 bg-transparent py-2 text-[14px] text-ink-black outline-none placeholder:text-smoke focus-visible:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={!draft.trim() || Boolean(thinking)}
              aria-label="Send"
              className="flex h-9 w-9 items-center justify-center rounded-[9px] bg-ink-black text-paper-white disabled:opacity-30"
            >
              <Send size={14} aria-hidden="true" />
            </button>
          </form>
          <p className="px-4 pb-2 text-[10px] text-smoke">Questions use a little AI credit. Jobs ask first.</p>
        </section>
      ) : null}

      {ping && !open ? (
        <button
          type="button"
          onClick={() => {
            setPing(null);
            if (ping.to) navigate(ping.to);
          }}
          className="room-enter fixed right-4 bottom-20 z-50 flex max-w-[320px] items-center gap-2.5 rounded-[14px] bg-paper-white px-3 py-2.5 text-left shadow-[0_12px_32px_-12px_rgba(13,29,54,0.5),0_0_0_1px_rgba(13,29,54,0.08)] sm:right-5 sm:bottom-24"
        >
          {roomById(ping.from) ? <AgentSeal room={roomById(ping.from) as Room} size={30} className="shrink-0" /> : null}
          <span className="text-[13px] leading-[1.35] text-ink-black">
            <span className="font-semibold">{roomById(ping.from)?.agent}: </span>
            {ping.text}
          </span>
        </button>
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
          {open ? 'Close' : isHome ? 'The Group Chat' : `Ask ${who}`}
        </span>
        <span className="relative">
          <AgentSeal room={room} size={40} />
          {unread ? (
            <span className="absolute -top-1 -right-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#c8372d] px-1 text-[11px] font-bold text-white">
              {unread}
            </span>
          ) : null}
        </span>
      </button>
    </>
  );
}
