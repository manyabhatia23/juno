// Juno's desk on the atrium: name any company and the council researches it in
// the background; switch between companies; and Juno's read of what to do next,
// based on what the project actually holds.

import { useEffect, useState, type FormEvent } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ArrowRight, Check, Loader2, Search } from 'lucide-react';
import { api } from '../lib/api';
import { cn } from '../lib/cn';
import type { ProjectSummary } from '../lib/api';
import {
  useABTests,
  useActivateProject,
  useAskJuno,
  useConcepts,
  useDeck,
  useJob,
  useProjects,
  useStartProject,
  useStatus,
} from '../lib/queries';
import { AgentSeal } from './AgentSeal';
import { roomById, type Room } from './rooms';
import { ArrowUpRight } from 'lucide-react';

// Suggestions only: any market can be typed, e.g. a new one to enter.
const MARKETS = [
  'United States',
  'United Kingdom',
  'Europe',
  'India',
  'Southeast Asia',
  'China',
  'Japan and Korea',
  'Middle East',
  'Latin America',
  'Global',
];

/** The search box: a company name is all it takes; the market is optional. */
export function CompanySearch({ dark = false }: { dark?: boolean }) {
  const [name, setName] = useState('');
  const [market, setMarket] = useState('');
  const [horizon, setHorizon] = useState<'immediate' | 'overarching'>('overarching');
  const [focus, setFocus] = useState('');
  const [lines, setLines] = useState<string[]>([]);
  const start = useStartProject();
  /** A company's product lines, offered as a focus (free, no AI). */
  function lookUpLines() {
    const company = name.trim();
    if (company.length < 2) return;
    void api.rangeLines(company).then((found) => setLines(found.lines)).catch(() => setLines([]));
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    const company = name.trim();
    if (company) start.mutate({ company, market: market.trim() || null, horizon, focus: focus.trim() || null }, { onSuccess: () => setName('') });
  }
  return (
    <form onSubmit={submit} className="flex w-full max-w-[560px] flex-col gap-2">
      <div
        className={cn(
          'flex items-center gap-2 rounded-[50px] border-[1.5px] py-1.5 pr-1.5 pl-5',
          dark ? 'border-paper-white/60 bg-ink-black/30' : 'border-ink-black/60 bg-paper-white/85',
        )}
      >
        <Search size={18} className={dark ? 'text-paper-white/80' : 'text-smoke'} aria-hidden="true" />
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          onBlur={lookUpLines}
          placeholder="Name a company or a product (e.g. Big Mac)"
          aria-label="Company or product to research"
          maxLength={120}
          className={cn(
            'min-w-0 flex-1 bg-transparent py-2 text-[20px] italic outline-none',
            dark ? 'text-paper-white placeholder:text-paper-white/60' : 'text-ink-black placeholder:text-smoke',
          )}
        />
        <button
          type="submit"
          disabled={!name.trim() || start.isPending}
          className="inline-flex items-center gap-2 rounded-[10px] bg-ink-black px-5 py-2.5 text-[14px] font-medium text-paper-white shadow-button hover:bg-signal-blue disabled:opacity-50"
        >
          {start.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
          Begin
        </button>
      </div>
      {/* Which customers the research is for; the personas and the plan follow it. */}
      <div className="flex flex-wrap items-center gap-2 pl-1">
        <label htmlFor="juno-market" className={cn('text-[14px]', dark ? 'text-paper-white/80' : 'text-graphite')}>
          Which market?
        </label>
        <input
          id="juno-market"
          list="juno-markets"
          value={market}
          onChange={(event) => setMarket(event.target.value)}
          placeholder="Let Juno decide"
          maxLength={60}
          className={cn(
            'min-w-0 flex-1 rounded-[10px] border px-3 py-1.5 text-[14px] outline-none',
            dark
              ? 'border-paper-white/40 bg-ink-black/30 text-paper-white placeholder:text-paper-white/60'
              : 'border-ink-black/20 bg-paper-white/85 text-ink-black placeholder:text-smoke',
          )}
        />
        <datalist id="juno-markets">
          {MARKETS.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </div>
      {/* Companies with many lines: market one, or the whole company. */}
      <div className="flex flex-wrap items-center gap-2 pl-1">
        <label htmlFor="juno-focus" className={cn('text-[14px]', dark ? 'text-paper-white/80' : 'text-graphite')}>
          What are we marketing?
        </label>
        <input
          id="juno-focus"
          list="juno-focuses"
          value={focus}
          onChange={(event) => setFocus(event.target.value)}
          placeholder="The whole company, or type a category"
          maxLength={80}
          className={cn(
            'min-w-0 flex-1 rounded-[10px] border px-3 py-1.5 text-[14px] outline-none',
            dark
              ? 'border-paper-white/40 bg-ink-black/30 text-paper-white placeholder:text-paper-white/60'
              : 'border-ink-black/20 bg-paper-white/85 text-ink-black placeholder:text-smoke',
          )}
        />
        <datalist id="juno-focuses">
          {lines.map((line) => (
            <option key={line} value={line} />
          ))}
        </datalist>
      </div>
      <div className="flex flex-wrap items-center gap-2 pl-1" role="group" aria-label="What kind of plan">
        <span className={cn('text-[14px]', dark ? 'text-paper-white/80' : 'text-graphite')}>What kind of plan?</span>
        {(
          [
            ['immediate', 'Next 90 days, around coming holidays'],
            ['overarching', 'Overarching, a year or two'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={horizon === id}
            onClick={() => setHorizon(id)}
            className={cn(
              'rounded-full px-3 py-1 text-[13px] ring-1 transition-colors',
              horizon === id
                ? dark
                  ? 'bg-paper-white text-ink-black ring-paper-white'
                  : 'bg-ink-black text-paper-white ring-ink-black'
                : dark
                  ? 'text-paper-white/80 ring-paper-white/40'
                  : 'bg-paper-white/85 text-graphite ring-ink-black/20',
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <p
        className={cn(
          'w-fit rounded-[14px] px-4 py-1.5 text-[15px] italic',
          dark ? 'text-paper-white/80' : 'bg-paper-white/80 text-graphite',
        )}
      >
        The agents search the web, write the brief and frameworks, and meet the customers. It
        takes about ten minutes and uses AI credits.
      </p>
      {start.error ? <p className="pl-5 text-[15px] text-signal-blue">{start.error.message}</p> : null}
    </form>
  );
}

/** Every company you have started, one tap to switch. */
export function CompanyChips({ projects }: { projects: ProjectSummary[] }) {
  const activate = useActivateProject();
  if (projects.length < 2) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[12px] font-medium text-ink-black/60">
        Your companies
      </span>
      {projects.map((project) => (
        <button
          key={project.id}
          type="button"
          disabled={project.active || activate.isPending}
          onClick={() => activate.mutate(project.id)}
          className={cn(
            'inline-flex items-center gap-1.5 rounded-[50px] border px-3 py-1 text-[15px] transition-colors',
            project.active
              ? 'border-ink-black bg-ink-black text-paper-white'
              : 'border-ink-black/40 bg-paper-white/70 text-ink-black hover:bg-paper-white',
          )}
        >
          {project.job_status === 'running' ? <Loader2 size={12} className="animate-spin" /> : null}
          {project.company.split(':')[0]}
        </button>
      ))}
    </div>
  );
}

interface Step {
  agent: Room['id'];
  label: string;
}

// The foundation job prints "[n/4]" and "[5/5]" as it moves through these.
const STEPS: Step[] = [
  { agent: 'library', label: 'Athena is searching the web for sources' },
  { agent: 'library', label: 'Athena is writing the market brief' },
  { agent: 'library', label: 'Athena is drafting SWOT, PESTLE and the brand audit' },
  { agent: 'archive', label: 'Cleo is binding the Campaign Foundation' },
  { agent: 'agora', label: 'The Agora is gathering customer personas' },
];

function currentStep(tail: string): number {
  const marks = [...tail.matchAll(/\[(\d)\/\d\]/g)];
  return marks.length ? Number(marks[marks.length - 1][1]) : 1;
}

/** Live progress while the council researches a new company. */
export function ResearchProgress({ project }: { project: ProjectSummary }) {
  const client = useQueryClient();
  const job = useJob(project.job_id ?? '');
  const status = job.data?.status ?? project.job_status;
  const step = currentStep(job.data?.output_tail ?? '');

  // When the research lands, every room has something new to show.
  useEffect(() => {
    if (status === 'completed' || status === 'failed') void client.invalidateQueries();
  }, [status, client]);

  // Only while research is under way (or just failed); a restart forgets old jobs.
  if (status !== 'running' && status !== 'failed') return null;
  return (
    <section className="flex flex-col gap-4 rounded-[16px] bg-paper-white p-6 shadow-glow">
      <span className="text-[12px] font-medium text-smoke">
        {status === 'failed' ? 'The research stopped' : `The council is researching ${project.company}`}
      </span>
      <ol className="flex flex-col gap-3">
        {STEPS.map((item, index) => {
          const n = index + 1;
          const done = status === 'running' ? n < step : false;
          const active = status === 'running' && n === step;
          const room = roomById(item.agent);
          return (
            <li key={item.label} className={cn('flex items-center gap-3', !done && !active && 'opacity-45')}>
              {room ? <AgentSeal room={room} size={34} className={active ? 'agent-float' : ''} /> : null}
              <span className="flex-1 text-[18px] text-ink-black">{item.label}</span>
              {done ? <Check size={18} className="text-signal-blue" aria-label="done" /> : null}
              {active ? <Loader2 size={18} className="animate-spin text-signal-blue" aria-label="working" /> : null}
            </li>
          );
        })}
      </ol>
      {status === 'failed' ? (
        <pre className="max-h-40 overflow-auto rounded-[12px] bg-ash-mist p-3 text-[12px] whitespace-pre-wrap">
          {job.data?.output_tail}
        </pre>
      ) : (
        <p className="text-[15px] italic text-smoke">
          You can walk the rooms meanwhile. They fill in as each agent finishes.
        </p>
      )}
    </section>
  );
}

interface Need {
  room: Room['id'];
  ask: string;
  state: string;
  ready: boolean;
}

/** Juno's read of the project: what each room can do for you right now. */
export function useNeeds(): { needs: Need[]; suggested: Room['id'] | null } {
  const status = useStatus().data;
  const deck = useDeck().data;
  const concepts = useConcepts().data ?? [];
  const tests = useABTests().data ?? [];
  const people = status?.personas.active ?? 0;
  const slides = deck?.slides.length ?? 0;
  const needs: Need[] = [
    {
      room: 'library',
      ask: 'Understand the market',
      state: slides ? `${slides} slides with charts, ready to present` : 'Waiting on the research',
      ready: slides > 0,
    },
    {
      room: 'agora',
      ask: 'Hear from the customers',
      state: people ? `${people} people ready to talk, or call` : 'No personas yet',
      ready: people > 0,
    },
    {
      room: 'scriptorium',
      ask: 'Ideas for the feed',
      state: concepts.length ? `${concepts.length} concepts drafted` : 'Nora can draft some for you',
      ready: people > 0,
    },
    {
      room: 'observatory',
      ask: 'Choose between ideas',
      state: tests.length ? `${tests.length} test judged` : 'Test two lines on the panel',
      ready: people > 0,
    },
    {
      room: 'archive',
      ask: 'Something to send the client',
      state: slides ? 'PowerPoint and Word, ready to download' : 'Waiting on the research',
      ready: slides > 0,
    },
  ];
  // Suggest the first sensible next step in the campaign's own order.
  const suggested = !slides
    ? null
    : !people
      ? 'library'
      : !concepts.length
        ? 'scriptorium'
        : !tests.length
          ? 'observatory'
          : 'archive';
  return { needs, suggested };
}

/** "What do you need today?": five purposes, each a door, one suggested. */
export function NeedsPanel({ onGo }: { onGo: (room: Room) => void }) {
  const { needs, suggested } = useNeeds();
  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col items-center gap-2 text-center">
        <h2 className="font-display text-[30px] text-ink-black">
          Pick up where you left off
        </h2>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {needs.map((need) => {
          const room = roomById(need.room);
          if (!room) return null;
          const isSuggested = need.room === suggested;
          return (
            <button
              key={need.room}
              type="button"
              onClick={() => onGo(room)}
              className={cn(
                'group flex flex-col items-start gap-3 rounded-[14px] bg-paper-white p-5 text-left shadow-hairline transition-all hover:-translate-y-0.5 hover:shadow-glow',
                isSuggested && 'shadow-[0_0_0_2px_var(--color-signal-blue)]',
                !need.ready && 'opacity-70',
              )}
            >
              <div className="flex w-full items-center justify-between">
                <AgentSeal room={room} size={40} />
                {isSuggested ? (
                  <span className="rounded-[6px] bg-signal-blue/10 px-2 py-0.5 text-[12px] font-medium text-signal-blue">
                    Juno suggests
                  </span>
                ) : null}
              </div>
              <span className="text-[21px] leading-[1.15] font-semibold text-ink-black">{need.ask}</span>
              <span className="text-[15px] italic text-smoke">{need.state}</span>
              <span className="mt-auto inline-flex items-center gap-1 text-[12px] font-medium text-signal-blue">
                {room.agent} <ArrowRight size={12} className="transition-transform group-hover:translate-x-1" />
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

/** The active project, or undefined while loading. */
export function useActiveProject(): { projects: ProjectSummary[]; active?: ProjectSummary } {
  const projects = useProjects().data ?? [];
  return { projects, active: projects.find((p) => p.active) };
}

// Replace [E:id] tags with numbered markers that match the source list.
function numbered(answer: string, ids: string[]): { text: string; marks: (number | string)[] } {
  const parts = answer.split(/\[E:\s*([A-Za-z0-9_]+)\]/);
  const marks: (number | string)[] = [];
  parts.forEach((part, i) => {
    if (i % 2 === 1) {
      const n = ids.indexOf(part);
      if (n >= 0) marks.push(n + 1);
    } else {
      marks.push(part);
    }
  });
  return { text: answer, marks };
}

/** "Ask away": a question box that answers from the research, with sources. */
export function AskJuno({ company, onGo }: { company: string; onGo: (room: Room) => void }) {
  const [question, setQuestion] = useState('');
  const ask = useAskJuno();
  function submit(event: FormEvent) {
    event.preventDefault();
    const q = question.trim();
    if (q) ask.mutate(q);
  }
  const answer = ask.data;
  const room = answer?.room ? roomById(answer.room) : undefined;
  const ids = answer?.sources.map((s) => s.id) ?? [];
  const body = answer ? numbered(answer.answer, ids) : null;
  return (
    <div className="flex w-full max-w-[600px] flex-col gap-3">
      <form
        onSubmit={submit}
        className="flex items-center gap-2 rounded-[12px] border border-ink-black/15 bg-paper-white/95 py-1.5 pr-1.5 pl-4 shadow-hairline"
      >
        <Search size={17} className="text-smoke" aria-hidden="true" />
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={`Ask anything about ${company}`}
          aria-label={`Ask Juno about ${company}`}
          maxLength={600}
          className="min-w-0 flex-1 bg-transparent py-2 text-[17px] text-ink-black outline-none placeholder:text-smoke"
        />
        <button
          type="submit"
          disabled={!question.trim() || ask.isPending}
          className="inline-flex items-center gap-2 rounded-[9px] bg-ink-black px-4 py-2.5 text-[14px] font-medium text-paper-white hover:bg-signal-blue disabled:opacity-40"
        >
          {ask.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
          Ask
        </button>
      </form>
      {!answer && !ask.isPending && !ask.error ? (
        <div className="flex flex-wrap gap-2">
          {[
            `What do customers complain about most?`,
            `Who should we target first?`,
            `What should the Instagram campaign lead with?`,
          ].map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setQuestion(q);
                ask.mutate(q);
              }}
              className="rounded-[9px] bg-paper-white/85 px-3 py-1.5 text-[14px] text-graphite shadow-hairline hover:text-ink-black"
            >
              {q}
            </button>
          ))}
        </div>
      ) : null}
      {ask.isPending ? (
        <p className="w-fit rounded-[10px] bg-paper-white/90 px-4 py-2 text-[15px] italic text-graphite">
          Juno is reading the research…
        </p>
      ) : null}
      {ask.error ? (
        <p className="w-fit rounded-[10px] bg-paper-white/90 px-4 py-2 text-[15px] text-signal-blue">
          {ask.error.message}
        </p>
      ) : null}
      {answer && body ? (
        <div className="flex flex-col gap-3 rounded-[14px] bg-paper-white/95 p-5 shadow-hairline">
          <p className="text-[17px] leading-[1.5] text-ink-black">
            {body.marks.map((m, i) =>
              typeof m === 'number' ? (
                <sup key={i} className="ml-0.5 text-[11px] font-semibold text-signal-blue">
                  {m}
                </sup>
              ) : (
                <span key={i}>{m}</span>
              ),
            )}
          </p>
          {answer.sources.length ? (
            <ol className="flex flex-col gap-1 border-t border-ink-black/10 pt-2 text-[13px] text-smoke">
              {answer.sources.map((s, i) => (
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
          {room ? (
            <button
              type="button"
              onClick={() => onGo(room)}
              className="inline-flex w-fit items-center gap-1 text-[14px] font-medium text-signal-blue hover:underline"
            >
              Go further in {room.name} <ArrowUpRight size={14} aria-hidden="true" />
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
