import { useState, type FormEvent } from 'react';
import { useParams } from 'react-router-dom';
import {
  CalibrationBadges,
  Card,
  ErrorState,
  Eyebrow,
  PageShell,
  PageTitle,
  PillButton,
  Skeleton,
  TextInput,
} from '../components/ui';
import { usePersona, useChat } from '../lib/queries';
import type { ChatTurn, Persona } from '../lib/api';

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '?';
  const letters = words.slice(0, 2).map((w) => w[0]?.toUpperCase() ?? '');
  return letters.join('') || '?';
}

// Persona avatar disc on the dusk gradient (the hero-only accent, reused at
// mark scale via the shared class). Sized for the header or beside bubbles.
function AvatarDisc({ name, size }: { name: string; size: 'sm' | 'lg' }) {
  return (
    <span
      aria-hidden="true"
      className={
        size === 'lg'
          ? 'bg-dusk-mark flex h-14 w-14 flex-none items-center justify-center rounded-full text-[16px] font-semibold text-paper-white'
          : 'bg-dusk-mark flex h-6 w-6 flex-none items-center justify-center rounded-full text-[10px] font-semibold text-paper-white'
      }
    >
      {initials(name)}
    </span>
  );
}

function HeaderCard({ persona }: { persona: Persona }) {
  const meta: string[] = [];
  if (persona.occupation) meta.push(persona.occupation);
  if (typeof persona.age === 'number') meta.push(String(persona.age));
  if (persona.segment_name) meta.push(persona.segment_name);
  return (
    <Card radius={26} className="flex items-start gap-4">
      <AvatarDisc name={persona.name} size="lg" />
      <div className="flex flex-col gap-2">
        <span className="text-[18px] font-semibold leading-[1.2] tracking-[-0.36px] text-ink-black">
          {persona.name}
        </span>
        {meta.length > 0 ? (
          <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">
            {meta.join(', ')}
          </span>
        ) : null}
        <CalibrationBadges calibration={persona.calibration} />
      </div>
    </Card>
  );
}

// Opening prompts offered on the intro card. Selecting one fills the input draft
// so the interviewer can edit before sending; it never auto-sends.
const SUGGESTED_QUESTIONS = [
  'What problem are you solving?',
  'What do you use today?',
  'What would make you switch?',
  'How do you decide what to buy?',
];

function IntroCard({ name, onPick }: { name: string; onPick: (question: string) => void }) {
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <PageTitle as="h2">Interview {name}</PageTitle>
      <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        Ask a question to begin. This persona answers in character, drawing on its synthesized
        profile, beliefs, and backstory.
      </p>
      <div className="flex flex-col gap-2">
        <Eyebrow>Try asking</Eyebrow>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((question) => (
            <PillButton key={question} variant="ghost" onClick={() => onPick(question)}>
              {question}
            </PillButton>
          ))}
        </div>
      </div>
    </Card>
  );
}

// Persona replies sit left as white glow-ring cards with a small speaker disc
// so transcripts stay legible in screenshots; the interviewer's own turns sit
// right with a signal-blue tint and ink text.
function MessageBubble({ turn, personaName }: { turn: ChatTurn; personaName: string }) {
  const isPersona = turn.role === 'persona';
  if (!isPersona) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-[22px] bg-[rgba(0,122,255,0.08)] p-4">
          <p className="whitespace-pre-wrap text-[16px] leading-[1.35] tracking-[-0.32px] text-ink-black">
            {turn.text}
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-end justify-start gap-2">
      <AvatarDisc name={personaName} size="sm" />
      <div className="max-w-[85%] rounded-[22px] bg-paper-white p-4 shadow-glow">
        <p className="whitespace-pre-wrap text-[16px] leading-[1.35] tracking-[-0.32px] text-ink-black">
          {turn.text}
        </p>
      </div>
    </div>
  );
}

// While the persona reply is in flight: a left-aligned typing bubble, which
// reads far better on stage than a pulsing button label.
function TypingBubble({ personaName }: { personaName: string }) {
  return (
    <div className="flex items-end justify-start gap-2">
      <AvatarDisc name={personaName} size="sm" />
      <div
        className="rounded-[22px] bg-paper-white px-4 py-3 shadow-glow"
        role="status"
        aria-label={`${personaName} is thinking`}
      >
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke [animation-delay:150ms]" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke [animation-delay:300ms]" />
        </span>
      </div>
    </div>
  );
}

export default function PersonaChat() {
  const { id = '' } = useParams<{ id: string }>();
  const personaQuery = usePersona(id);
  const chat = useChat(id);

  // Local canonical turns: the API returns the full updated history on every
  // exchange, so we replace state with the server's array on success.
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || chat.isPending) return;
    setDraft('');
    chat.mutate(
      { turns, message },
      { onSuccess: (res) => setTurns(res.turns) },
    );
  }

  function retry() {
    const last = chat.variables;
    if (!last) return;
    chat.mutate(last, { onSuccess: (res) => setTurns(res.turns) });
  }

  // While a turn is in flight, show the just-sent interviewer message
  // optimistically ahead of the persona's reply.
  const pending =
    chat.isPending && chat.variables
      ? ([{ role: 'moderator', text: chat.variables.message }] as ChatTurn[])
      : [];
  const visible = [...turns, ...pending];

  if (personaQuery.isLoading) {
    return (
      <PageShell>
        <Skeleton className="mx-auto h-28 w-full max-w-[720px]" radius={26} />
        <Skeleton className="mx-auto h-64 w-full max-w-[720px]" radius={22} />
      </PageShell>
    );
  }

  if (personaQuery.isError || !personaQuery.data) {
    return (
      <PageShell>
        <ErrorState
          message="This persona could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void personaQuery.refetch()}
        />
      </PageShell>
    );
  }

  const persona = personaQuery.data;

  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[720px] flex-col gap-4">
        <HeaderCard persona={persona} />
        {visible.length === 0 ? (
          <IntroCard name={persona.name} onPick={setDraft} />
        ) : (
          visible.map((turn, i) => (
            <MessageBubble key={i} turn={turn} personaName={persona.name} />
          ))
        )}
        {chat.isPending ? <TypingBubble personaName={persona.name} /> : null}

        {chat.isError ? (
          <Card radius={22} className="shadow-hairline">
            <ErrorState
              className="py-0"
              message="That message did not go through. The persona service may be busy."
              onRetry={retry}
            />
          </Card>
        ) : null}

        <form onSubmit={submit} className="flex items-center gap-3">
          <TextInput
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={`Ask ${persona.name} a question`}
            disabled={chat.isPending}
            className="min-w-0 flex-1"
          />
          <PillButton type="submit" variant="primary" disabled={chat.isPending || !draft.trim()}>
            Send
          </PillButton>
        </form>
      </div>
    </PageShell>
  );
}
