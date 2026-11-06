// A group conversation in the Agora: pick up to three people, give them a
// topic, watch them talk it over (a two-round round table, revealed one turn
// at a time), then join in. Each time you speak, the conversation so far goes
// back to the round table so they answer you and each other.

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { ArrowLeft, Check, Loader2, Send, Users, X } from 'lucide-react';
import { cn } from '../lib/cn';
import type { PanelTurn, PersonaSummary } from '../lib/api';
import { usePanelTable, usePersona, useStatus } from '../lib/queries';
import { PersonaPortrait } from './PersonaPortrait';

const MAX_PEOPLE = 3;
const REVEAL_MS = 1400;
const CONTEXT_TURNS = 10;

type Message =
  | { kind: 'persona'; personaId: string; name: string; text: string }
  | { kind: 'me'; text: string };

function quoteOf(profile: Record<string, unknown> | undefined): string {
  const quote = profile?.quote;
  return typeof quote === 'string' ? quote : '';
}

/** One selectable profile card in step 1. */
function ProfileCard({
  persona,
  picked,
  disabled,
  onToggle,
}: {
  persona: PersonaSummary;
  picked: boolean;
  disabled: boolean;
  onToggle: () => void;
}) {
  const detail = usePersona(persona.id).data;
  const profile = detail?.profile as Record<string, unknown> | undefined;
  const quote = quoteOf(profile);
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled && !picked}
      aria-pressed={picked}
      className={cn(
        'relative flex flex-col gap-2 rounded-[14px] bg-paper-white p-4 text-left shadow-hairline transition-all',
        picked ? 'ring-2 ring-signal-blue' : 'hover:shadow-glow',
        disabled && !picked && 'opacity-45',
      )}
    >
      {picked ? (
        <span className="absolute top-3 right-3 flex h-6 w-6 items-center justify-center rounded-full bg-signal-blue text-paper-white">
          <Check size={14} aria-hidden="true" />
        </span>
      ) : null}
      <div className="flex items-center gap-3 pr-6">
        <PersonaPortrait persona={{ ...persona, profile }} size={52} />
        <div className="flex min-w-0 flex-col">
          <span className="text-[16px] font-semibold text-ink-black">{persona.name}</span>
          <span className="text-[13px] text-smoke">
            {[persona.age, persona.occupation].filter(Boolean).join(' · ')}
          </span>
        </div>
      </div>
      {persona.segment_name ? (
        <span className="w-fit rounded-md bg-signal-blue/10 px-2 py-0.5 text-[12px] text-signal-blue">
          {persona.segment_name}
        </span>
      ) : null}
      {quote ? <p className="line-clamp-3 text-[14px] italic leading-[1.45] text-graphite">“{quote}”</p> : null}
    </button>
  );
}

function Bubble({ message, persona }: { message: Message; persona?: PersonaSummary }) {
  if (message.kind === 'me') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[78%] rounded-[14px] rounded-br-[4px] bg-ink-black px-4 py-2.5 text-[15px] leading-[1.45] text-paper-white">
          {message.text}
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-end gap-2.5">
      {persona ? <PersonaPortrait persona={persona} size={36} /> : null}
      <div className="flex max-w-[78%] flex-col gap-1">
        <span className="pl-1 text-[12px] font-medium text-smoke">{message.name}</span>
        <div className="rounded-[14px] rounded-bl-[4px] bg-paper-white px-4 py-2.5 text-[15px] leading-[1.45] text-ink-black shadow-hairline">
          {message.text}
        </div>
      </div>
    </div>
  );
}

function Typing({ persona }: { persona?: PersonaSummary }) {
  return (
    <div className="flex items-end gap-2.5" aria-live="polite" aria-label={`${persona?.name ?? 'Someone'} is typing`}>
      {persona ? <PersonaPortrait persona={persona} size={36} /> : null}
      <div className="flex gap-1 rounded-[14px] rounded-bl-[4px] bg-paper-white px-4 py-3 shadow-hairline">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="h-1.5 w-1.5 animate-bounce rounded-full bg-smoke"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  );
}

function asMessages(turns: PanelTurn[]): Message[] {
  return turns.map((t) => ({ kind: 'persona', personaId: t.persona_id, name: t.persona_name, text: t.text }));
}

interface GroupConversationProps {
  personas: PersonaSummary[];
  /** Persona ids picked when the flow opens. */
  initial: string[];
  onClose: () => void;
}

export function GroupConversation({ personas, initial, onClose }: GroupConversationProps) {
  const available = useMemo(() => personas.filter((p) => p.status === 'active'), [personas]);
  const byId = useMemo(() => new Map(available.map((p) => [p.id, p])), [available]);
  const [picked, setPicked] = useState<string[]>(() => {
    const start = initial.filter((id) => byId.has(id));
    for (const p of available) if (start.length < MAX_PEOPLE && !start.includes(p.id)) start.push(p.id);
    return start.slice(0, MAX_PEOPLE);
  });
  const [step, setStep] = useState<'pick' | 'topic' | 'chat'>('pick');
  const [topic, setTopic] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [shown, setShown] = useState(0);
  const [draft, setDraft] = useState('');
  const table = usePanelTable();
  const brand = (useStatus().data?.company ?? 'the brand').split(':')[0].trim();
  const end = useRef<HTMLDivElement>(null);

  // Reveal new turns one at a time, with a typing indicator in between.
  useEffect(() => {
    if (shown >= messages.length) return undefined;
    const next = messages[shown];
    const delay = next.kind === 'me' ? 0 : REVEAL_MS;
    const timer = window.setTimeout(() => setShown((n) => n + 1), delay);
    return () => window.clearTimeout(timer);
  }, [shown, messages]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [shown, table.isPending]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const people = picked.map((id) => byId.get(id)).filter((p): p is PersonaSummary => Boolean(p));
  const suggestions = [
    `What would make you choose ${brand}?`,
    'Which Instagram post would stop your scroll, and why?',
    `What would make you switch away from ${brand}?`,
    `Where do you usually hear about ${brand}?`,
  ];

  function toggle(id: string) {
    setPicked((prev) =>
      prev.includes(id) ? prev.filter((p) => p !== id) : prev.length < MAX_PEOPLE ? [...prev, id] : prev,
    );
  }

  function start(event?: FormEvent) {
    event?.preventDefault();
    const prompt = topic.trim();
    if (!prompt || !picked.length) return;
    setStep('chat');
    setMessages([{ kind: 'me', text: prompt }]);
    setShown(0);
    table.mutate(
      { prompt, persona_ids: picked, rounds: 2 },
      {
        onSuccess: (panel) => {
          if (panel.kind === 'table') setMessages((prev) => [...prev, ...asMessages(panel.result)]);
        },
      },
    );
  }

  function join(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || table.isPending) return;
    const history = messages
      .slice(-CONTEXT_TURNS)
      .map((m) => (m.kind === 'me' ? `Marketer: ${m.text}` : `${m.name}: ${m.text}`))
      .join('\n');
    const prompt = `${history}\n\nThe marketer joins the conversation and says: ${text}\nRespond to the marketer and to each other.`;
    setDraft('');
    setMessages((prev) => [...prev, { kind: 'me', text }]);
    table.mutate(
      { prompt, persona_ids: picked, rounds: 1 },
      {
        onSuccess: (panel) => {
          if (panel.kind === 'table') setMessages((prev) => [...prev, ...asMessages(panel.result)]);
        },
      },
    );
  }

  const nextUp = messages[shown];
  const typingFor = nextUp && nextUp.kind === 'persona' ? byId.get(nextUp.personaId) : undefined;

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-stretch justify-center bg-black/40 p-0 backdrop-blur-[2px] md:items-center md:p-6" role="dialog" aria-modal="true" aria-label="Group conversation">
      <div className="flex h-full w-full max-w-[880px] flex-col overflow-hidden bg-ash-mist shadow-2xl md:h-[min(860px,92vh)] md:rounded-[18px]">
        <header className="flex items-center gap-3 border-b border-gilt bg-paper-white px-5 py-3.5">
          {step !== 'pick' ? (
            <button
              type="button"
              onClick={() => setStep(step === 'chat' ? 'topic' : 'pick')}
              aria-label="Back"
              className="rounded-md p-1 text-smoke hover:bg-gilt-soft hover:text-ink-black"
            >
              <ArrowLeft size={18} />
            </button>
          ) : (
            <Users size={18} className="text-signal-blue" aria-hidden="true" />
          )}
          <div className="flex min-w-0 flex-1 flex-col">
            <span className="font-display text-[20px] leading-tight text-ink-black">
              {step === 'pick' ? 'Who joins the conversation?' : step === 'topic' ? 'What should they talk about?' : 'In conversation'}
            </span>
            {step !== 'pick' ? (
              <span className="truncate text-[13px] text-smoke">
                {people.map((p) => p.name).join(', ')}
                {step === 'chat' ? (
                  <>
                    {' · '}
                    <button type="button" onClick={() => setStep('pick')} className="text-signal-blue hover:underline">
                      Change people
                    </button>
                  </>
                ) : null}
              </span>
            ) : (
              <span className="text-[13px] text-smoke">Pick up to three. They will talk it over, then you can join in.</span>
            )}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-smoke hover:bg-gilt-soft hover:text-ink-black">
            <X size={18} />
          </button>
        </header>

        {step === 'pick' ? (
          <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {available.map((p) => (
                <ProfileCard
                  key={p.id}
                  persona={p}
                  picked={picked.includes(p.id)}
                  disabled={picked.length >= MAX_PEOPLE}
                  onToggle={() => toggle(p.id)}
                />
              ))}
            </div>
            <div className="mt-auto flex items-center justify-between gap-3">
              <span className="text-[14px] text-smoke">
                {picked.length} of {MAX_PEOPLE} chosen
              </span>
              <button
                type="button"
                disabled={!picked.length}
                onClick={() => setStep(messages.length ? 'chat' : 'topic')}
                className="rounded-[10px] bg-ink-black px-5 py-2.5 text-[14px] font-medium text-paper-white hover:opacity-90 disabled:opacity-40"
              >
                {messages.length ? 'Back to the conversation' : 'Next'}
              </button>
            </div>
          </div>
        ) : null}

        {step === 'topic' ? (
          <form onSubmit={start} className="flex flex-1 flex-col gap-4 overflow-y-auto p-5">
            <div className="flex -space-x-2">
              {people.map((p) => (
                <span key={p.id} className="rounded-full ring-2 ring-paper-white">
                  <PersonaPortrait persona={p} size={44} />
                </span>
              ))}
            </div>
            <textarea
              value={topic}
              onChange={(event) => setTopic(event.target.value)}
              rows={3}
              placeholder="Ask them something, or share an idea for them to react to"
              aria-label="Topic for the group"
              className="w-full resize-none rounded-[14px] bg-paper-white p-4 text-[16px] text-ink-black shadow-hairline outline-none placeholder:text-smoke focus-visible:ring-2 focus-visible:ring-signal-blue"
            />
            <div className="flex flex-wrap gap-2">
              {suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setTopic(s)}
                  className="rounded-[9px] bg-paper-white px-3 py-1.5 text-[14px] text-graphite shadow-hairline hover:text-ink-black"
                >
                  {s}
                </button>
              ))}
            </div>
            <div className="mt-auto flex items-center justify-between gap-3">
              <span className="text-[13px] text-smoke">Starting the conversation uses AI credits.</span>
              <button
                type="submit"
                disabled={!topic.trim()}
                className="rounded-[10px] bg-ink-black px-5 py-2.5 text-[14px] font-medium text-paper-white hover:opacity-90 disabled:opacity-40"
              >
                Start the conversation
              </button>
            </div>
          </form>
        ) : null}

        {step === 'chat' ? (
          <>
            <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-5">
              {messages.slice(0, shown).map((m, i) => (
                <Bubble key={i} message={m} persona={m.kind === 'persona' ? byId.get(m.personaId) : undefined} />
              ))}
              {shown < messages.length && typingFor ? <Typing persona={typingFor} /> : null}
              {table.isPending && shown >= messages.length ? (
                <div className="flex items-center gap-2 text-[14px] italic text-smoke">
                  <Loader2 size={14} className="animate-spin" aria-hidden="true" /> They are thinking it over…
                </div>
              ) : null}
              {table.error ? <p className="text-[14px] text-signal-blue">{table.error.message}</p> : null}
              <div ref={end} />
            </div>
            <form onSubmit={join} className="flex flex-col gap-1.5 border-t border-gilt bg-paper-white px-4 py-3">
              <div className="flex items-center gap-2">
                <input
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder={`Join in: say something to ${people.map((p) => p.name.split(' ')[0]).join(', ')}`}
                  aria-label="Your message to the group"
                  disabled={table.isPending}
                  className="min-w-0 flex-1 rounded-[10px] bg-ash-mist px-4 py-2.5 text-[15px] text-ink-black outline-none placeholder:text-smoke focus-visible:ring-2 focus-visible:ring-signal-blue disabled:opacity-60"
                />
                <button
                  type="submit"
                  disabled={!draft.trim() || table.isPending}
                  aria-label="Send"
                  className="flex h-10 w-10 items-center justify-center rounded-[10px] bg-ink-black text-paper-white hover:opacity-90 disabled:opacity-40"
                >
                  <Send size={16} aria-hidden="true" />
                </button>
              </div>
              <span className="pl-1 text-[12px] text-smoke">Each message uses AI credits.</span>
            </form>
          </>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}
