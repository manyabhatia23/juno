import { useState, type FormEvent, type ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import { Badge, Card, PageShell, PillButton, Skeleton } from '../components/ui';
import { usePersona, useChat } from '../lib/queries';
import type { ChatTurn, Persona } from '../lib/api';

// Dusk gradient (hero-only accent) reused for the persona avatar disc.
const DUSK =
  'linear-gradient(180deg, #4a7ff2 0%, #7b7ed8 30%, #c98ab5 65%, #e8a87c 100%)';

// The live backend serializes `calibration` as an object; the frozen api.ts
// types it as `string | null`. Parse defensively so both shapes render.
interface Calibration {
  adherence?: number;
  consistency?: number;
  sycophancy_ok?: boolean;
  passed?: boolean;
  notes?: string;
}

function parseCalibration(raw: unknown): Calibration | null {
  if (!raw) return null;
  if (typeof raw === 'string') {
    try {
      const parsed: unknown = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? (parsed as Calibration) : null;
    } catch {
      return null;
    }
  }
  if (typeof raw === 'object') return raw as Calibration;
  return null;
}

function CalibrationBadges({ raw }: { raw: unknown }) {
  const cal = parseCalibration(raw);
  if (!cal) return null;
  const badges: ReactNode[] = [];
  if (typeof cal.adherence === 'number') {
    badges.push(
      <Badge key="adh" variant="neutral">
        adherence {cal.adherence.toFixed(2)}
      </Badge>,
    );
  }
  if (typeof cal.consistency === 'number') {
    badges.push(
      <Badge key="con" variant="neutral">
        consistency {cal.consistency.toFixed(2)}
      </Badge>,
    );
  }
  if (cal.sycophancy_ok === true) {
    badges.push(
      <Badge key="syc" variant="blue-tint">
        objects honestly
      </Badge>,
    );
  }
  if (badges.length === 0) return null;
  return <div className="flex flex-wrap gap-2">{badges}</div>;
}

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '?';
  const letters = words.slice(0, 2).map((w) => w[0]?.toUpperCase() ?? '');
  return letters.join('') || '?';
}

function HeaderCard({ persona }: { persona: Persona }) {
  const meta: string[] = [];
  if (persona.occupation) meta.push(persona.occupation);
  if (typeof persona.age === 'number') meta.push(String(persona.age));
  if (persona.segment_name) meta.push(persona.segment_name);
  return (
    <Card radius={26} className="flex items-start gap-4">
      <span
        aria-hidden="true"
        className="flex h-14 w-14 flex-none items-center justify-center rounded-full text-[16px] font-semibold text-paper-white"
        style={{ backgroundImage: DUSK }}
      >
        {initials(persona.name)}
      </span>
      <div className="flex flex-col gap-2">
        <span className="text-[18px] font-semibold leading-[1.2] tracking-[-0.36px] text-ink-black">
          {persona.name}
        </span>
        {meta.length > 0 ? (
          <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">
            {meta.join(', ')}
          </span>
        ) : null}
        <CalibrationBadges raw={persona.calibration} />
      </div>
    </Card>
  );
}

function IntroCard({ name }: { name: string }) {
  return (
    <Card radius={26} className="flex flex-col gap-3">
      <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Interview {name}
      </h2>
      <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        Ask a question to begin. This persona answers in character, drawing on its synthesized
        profile, beliefs, and backstory.
      </p>
    </Card>
  );
}

function MessageBubble({ turn }: { turn: ChatTurn }) {
  // Persona replies sit left as white glow-ring cards; the interviewer's own
  // turns sit right with a signal-blue tint and ink text.
  const isPersona = turn.role === 'persona';
  return (
    <div className={isPersona ? 'flex justify-start' : 'flex justify-end'}>
      <div
        className={
          isPersona
            ? 'max-w-[85%] rounded-[22px] bg-paper-white p-4 shadow-glow'
            : 'max-w-[85%] rounded-[22px] bg-[rgba(0,122,255,0.08)] p-4'
        }
      >
        <p className="whitespace-pre-wrap text-[16px] leading-[1.35] tracking-[-0.32px] text-ink-black">
          {turn.text}
        </p>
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
        <Skeleton className="h-28 w-full" radius={26} />
        <Skeleton className="h-64 w-full max-w-[720px]" radius={22} />
      </PageShell>
    );
  }

  if (personaQuery.isError || !personaQuery.data) {
    return (
      <PageShell>
        <Card radius={26} className="flex flex-col items-start gap-4">
          <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            We could not load this persona
          </h2>
          <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            The persona service did not respond. Check that the backend is running and try again.
          </p>
          <PillButton variant="ghost" onClick={() => personaQuery.refetch()}>
            Retry
          </PillButton>
        </Card>
      </PageShell>
    );
  }

  const persona = personaQuery.data;

  return (
    <PageShell>
      <HeaderCard persona={persona} />

      <div className="flex w-full max-w-[720px] flex-col gap-4">
        {visible.length === 0 ? (
          <IntroCard name={persona.name} />
        ) : (
          visible.map((turn, i) => <MessageBubble key={i} turn={turn} />)
        )}

        {chat.isError ? (
          <Card radius={22} className="flex flex-col items-start gap-3 shadow-hairline">
            <p className="text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
              That message did not go through. The persona service may be busy.
            </p>
            <PillButton variant="ghost" onClick={retry}>
              Retry
            </PillButton>
          </Card>
        ) : null}

        <form onSubmit={submit} className="flex items-center gap-3">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={`Ask ${persona.name} a question`}
            disabled={chat.isPending}
            className="min-w-0 flex-1 rounded-[50px] bg-paper-white px-5 py-3 text-[14px] leading-none tracking-[-0.28px] text-ink-black shadow-hairline outline-none placeholder:text-smoke focus:shadow-glow disabled:opacity-60"
          />
          <PillButton type="submit" variant="primary" disabled={chat.isPending || !draft.trim()}>
            {chat.isPending ? <span className="animate-pulse">Thinking</span> : 'Send'}
          </PillButton>
        </form>
      </div>
    </PageShell>
  );
}
