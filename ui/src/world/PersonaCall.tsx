// A voice call with a persona, in the browser: you speak, the browser turns
// your words into text, the persona answers through the call endpoint (the
// chat tuned for speech: short, natural, saved with the written conversation),
// and the reply is read aloud. With an ElevenLabs key on the server the voice
// is a studio voice; otherwise the most natural voice installed is used.
// Suggested questions sit under the captions and follow the conversation.

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { Keyboard, Lightbulb, Mic, MicOff, PhoneOff, X } from 'lucide-react';
import { cn } from '../lib/cn';
import type { ChatResponse, ChatTurn, Persona } from '../lib/api';
import { useStatus } from '../lib/queries';
import { brandName, nextSuggestions } from './callQuestions';

// ---------------------------------------------------------------- speech types
// The DOM library does not ship the Web Speech recognition types everywhere,
// so declare the small part this component uses.
interface RecognitionAlternative {
  transcript: string;
}
interface RecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: RecognitionAlternative;
}
interface RecognitionEvent {
  readonly resultIndex: number;
  readonly results: { readonly length: number; [index: number]: RecognitionResult };
}
interface RecognitionErrorEvent {
  readonly error: string;
}
interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: RecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: RecognitionCtor;
    webkitSpeechRecognition?: RecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

// ------------------------------------------------------------ persona's voice
type Gender = 'female' | 'male' | 'unknown';

function profileText(persona: Persona, ...keys: string[]): string {
  return keys
    .map((key) => persona.profile[key])
    .filter((value): value is string => typeof value === 'string')
    .join(' ')
    .toLowerCase();
}

function personaGender(persona: Persona): Gender {
  const text = profileText(persona, 'gender', 'pronouns', 'sex');
  if (/\b(female|woman|she|her)\b/.test(text)) return 'female';
  if (/\b(male|man|he|him)\b/.test(text)) return 'male';
  return 'unknown';
}

function personaLang(persona: Persona): string {
  const text = profileText(persona, 'residence', 'location', 'nationality', 'country', 'city');
  if (/\b(uk|united kingdom|britain|british|england|english|scotland|wales|london|manchester)\b/.test(text))
    return 'en-GB';
  if (/\b(australia|australian|sydney|melbourne)\b/.test(text)) return 'en-AU';
  if (/\b(ireland|irish|dublin)\b/.test(text)) return 'en-IE';
  if (/\b(india|indian|mumbai|delhi|bangalore)\b/.test(text)) return 'en-IN';
  return 'en-US';
}

const FEMALE_VOICE =
  /female|samantha|karen|serena|kate|stephanie|martha|moira|tessa|victoria|zira|susan|hazel|libby|sonia|jenny|aria|ava|allison|fiona|catherine|flo|sandy|shelley|grandma/i;
const MALE_VOICE =
  /\bmale|daniel|arthur|alex|fred|oliver|george|ryan|guy|david|mark|james|thomas|aaron|rishi|reed|rocko|eddy|grandpa|gordon/i;

function hash(text: string): number {
  let h = 0;
  for (const ch of text) h = (h * 31 + ch.charCodeAt(0)) | 0;
  return Math.abs(h);
}

/** Pick a voice for the persona: their accent first, then a voice of their gender. */
function pickVoice(voices: SpeechSynthesisVoice[], persona: Persona): SpeechSynthesisVoice | null {
  const lang = personaLang(persona);
  const gender = personaGender(persona);
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  const local = english.filter((v) => v.lang.replace('_', '-').toLowerCase() === lang.toLowerCase());
  const pool = local.length > 0 ? local : english;
  const byGender = pool.filter((v) =>
    gender === 'female'
      ? FEMALE_VOICE.test(v.name) && !MALE_VOICE.test(v.name.replace(/female/i, ''))
      : gender === 'male'
        ? MALE_VOICE.test(v.name) && !/female/i.test(v.name)
        : true,
  );
  const candidates = byGender.length > 0 ? byGender : pool;
  if (candidates.length === 0) return voices[0] ?? null;
  // Better-sounding voices first, then a stable choice per persona so two
  // people of the same accent and gender do not share a voice when avoidable.
  const ranked = [...candidates].sort((a, b) => naturalness(b) - naturalness(a));
  const top = naturalness(ranked[0]);
  const best = ranked.filter((v) => naturalness(v) === top);
  return best[hash(persona.id) % best.length];
}

/** How human a browser voice tends to sound: premium/neural voices beat the defaults. */
function naturalness(voice: SpeechSynthesisVoice): number {
  const name = voice.name;
  if (/premium|neural|natural/i.test(name)) return 3;
  if (/enhanced|siri/i.test(name)) return 2;
  if (/google (uk|us)|google english/i.test(name) || !voice.localService) return 1;
  return 0;
}

/** The ElevenLabs voice slot for the persona: accent, gender, age band. */
function voiceSlot(persona: Persona): string {
  const lang = personaLang(persona);
  let gender = personaGender(persona);
  if (gender === 'unknown') gender = hash(persona.id) % 2 ? 'female' : 'male';
  const age = typeof persona.age === 'number' ? persona.age : 35;
  const band = age >= 45 ? 'older' : 'younger';
  if (lang === 'en-AU' && gender === 'male') return 'au_male_younger';
  const accent = lang === 'en-GB' || lang === 'en-IE' || lang === 'en-AU' ? 'uk' : 'us';
  return `${accent}_${gender}_${band}`;
}

const GREETINGS = [
  (name: string) => `Hi, it's ${name}.`,
  (name: string) => `Hello? Oh, hi! ${name} here.`,
  (name: string) => `Hey, it's ${name}. How's it going?`,
  (name: string) => `Hiya, ${name} speaking.`,
];

const TIP_KEY = 'agora.voiceTip.v1';

function tipSeen(): boolean {
  try {
    return window.localStorage.getItem(TIP_KEY) === '1';
  } catch {
    return false;
  }
}

function markTipSeen(): void {
  try {
    window.localStorage.setItem(TIP_KEY, '1');
  } catch {
    // Not remembered; the tip may show again next call.
  }
}

interface CallResponse extends ChatResponse {
  spoken?: string;
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`request failed: ${res.status}`);
  return (await res.json()) as T;
}

function voiceTuning(persona: Persona): { pitch: number; rate: number } {
  const gender = personaGender(persona);
  let pitch = gender === 'female' ? 1.05 : gender === 'male' ? 0.92 : 1;
  let rate = 1;
  const age = typeof persona.age === 'number' ? persona.age : null;
  if (age !== null && age >= 55) {
    pitch -= 0.06;
    rate = 0.92;
  } else if (age !== null && age < 30) {
    rate = 1.04;
  }
  return { pitch, rate };
}

/** Split a reply into sentence-sized chunks; long single utterances get cut off in Chrome,
 * and a short pause between sentences sounds far less like a machine reading. */
function chunks(text: string): string[] {
  const parts = text.match(/[^.!?]+[.!?]+["”’)]*|\S[^.!?]*$/g) ?? [text];
  return parts.map((p) => p.trim()).filter(Boolean);
}

function initials(name: string): string {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() ?? '')
      .join('') || '?'
  );
}

function clock(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

// A short two-tone ring, generated so there is no audio file to ship.
function ringTone(): () => void {
  try {
    const Ctx =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return () => undefined;
    const ctx = new Ctx();
    const gain = ctx.createGain();
    gain.gain.value = 0;
    gain.connect(ctx.destination);
    [440, 480].forEach((freq) => {
      const osc = ctx.createOscillator();
      osc.frequency.value = freq;
      osc.connect(gain);
      osc.start();
    });
    const now = ctx.currentTime;
    for (const start of [0, 0.6]) {
      gain.gain.setValueAtTime(0, now + start);
      gain.gain.linearRampToValueAtTime(0.06, now + start + 0.03);
      gain.gain.setValueAtTime(0.06, now + start + 0.35);
      gain.gain.linearRampToValueAtTime(0, now + start + 0.4);
    }
    return () => void ctx.close();
  } catch {
    return () => undefined;
  }
}

// ------------------------------------------------------------------ medallion
type Activity = 'idle' | 'listening' | 'thinking' | 'speaking';

/** Engraved monogram: initials in Cinzel inside milled gold rings. */
function Monogram({ name, activity, ringing }: { name: string; activity: Activity; ringing: boolean }) {
  const ticks = Array.from({ length: 72 }, (_, i) => i * 5);
  return (
    <div className="relative flex h-[220px] w-[220px] items-center justify-center md:h-[260px] md:w-[260px]">
      {/* Pulsing rings while ringing; a breathing ring while they speak or listen. */}
      {ringing
        ? [0, 1, 2].map((i) => (
            <span
              key={i}
              className="call-ring absolute inset-6 rounded-[50%] border border-gilt/70"
              style={{ animationDelay: `${i * 0.5}s` }}
            />
          ))
        : null}
      {!ringing && activity === 'speaking' ? (
        <>
          <span className="call-speak absolute inset-3 rounded-[50%] border-2 border-gilt" />
          <span
            className="call-speak absolute inset-0 rounded-[50%] border border-gilt/50"
            style={{ animationDelay: '0.25s' }}
          />
        </>
      ) : null}
      {!ringing && activity === 'listening' ? (
        <span className="call-listen absolute inset-4 rounded-[50%] border border-[#b9c79a]/80" />
      ) : null}
      {!ringing && activity === 'thinking' ? (
        <span className="call-think absolute inset-4 rounded-[50%] border-2 border-dashed border-gilt/70" />
      ) : null}
      <svg viewBox="0 0 200 200" className="relative h-[78%] w-[78%]" aria-hidden="true">
        <defs>
          <radialGradient id="coin" cx="38%" cy="32%" r="75%">
            <stop offset="0" stopColor="#5a3c22" />
            <stop offset="1" stopColor="#1e1208" />
          </radialGradient>
        </defs>
        <circle cx="100" cy="100" r="98" fill="url(#coin)" stroke="#c9a25c" strokeWidth="2.5" />
        {ticks.map((deg) => (
          <line
            key={deg}
            x1="100"
            y1="6"
            x2="100"
            y2={deg % 30 === 0 ? 15 : 11}
            stroke="#c9a25c"
            strokeWidth={deg % 30 === 0 ? 1.4 : 0.7}
            transform={`rotate(${deg} 100 100)`}
          />
        ))}
        <circle cx="100" cy="100" r="80" fill="none" stroke="#c9a25c" strokeWidth="1" />
        <circle cx="100" cy="100" r="75" fill="none" stroke="#c9a25c" strokeWidth="0.6" strokeDasharray="1.5 3" />
        <circle cx="100" cy="100" r="68" fill="none" stroke="#c9a25c" strokeWidth="1.4" />
        <text
          x="100"
          y="100"
          textAnchor="middle"
          dominantBaseline="central"
          fontFamily="Cinzel, serif"
          fontSize="54"
          letterSpacing="3"
          fill="#e8c77e"
        >
          {initials(name)}
        </text>
      </svg>
    </div>
  );
}

// ------------------------------------------------------------------- the call
interface PersonaCallProps {
  persona: Persona;
  turns: ChatTurn[];
  chatId: string | null;
  /** Each exchange is handed back so the written transcript stays in step. */
  onReply: (res: ChatResponse) => void;
  onClose: () => void;
}

type Phase = 'ringing' | 'connected';

export function PersonaCall({ persona, turns, chatId, onReply, onClose }: PersonaCallProps) {
  const firstName = persona.name.split(/\s+/)[0] ?? persona.name;
  const Ctor = recognitionCtor();
  const brand = brandName(useStatus().data?.company);

  const [phase, setPhase] = useState<Phase>('ringing');
  const [activity, setActivity] = useState<Activity>('idle');
  const [seconds, setSeconds] = useState(0);
  const [muted, setMuted] = useState(false);
  const [heard, setHeard] = useState('');
  const [said, setSaid] = useState('');
  const [notice, setNotice] = useState<string | null>(
    Ctor ? null : 'This browser cannot hear you, so type instead. Their replies are still spoken aloud.',
  );
  const [typing, setTyping] = useState(!Ctor);
  const [draft, setDraft] = useState('');
  const asked = useRef(new Set<string>());
  const [suggestions, setSuggestions] = useState<string[]>(() =>
    nextSuggestions(persona, brandName(null), '', new Set()),
  );
  const [studio, setStudio] = useState(false);
  const [tip, setTip] = useState(false);

  // Live values the speech callbacks read without re-binding.
  const turnsRef = useRef(turns);
  const chatIdRef = useRef(chatId);
  const recognition = useRef<Recognition | null>(null);
  const live = useRef(true);
  const mutedRef = useRef(false);
  const busy = useRef(false); // thinking or speaking: do not listen
  const silence = useRef(0);
  const finalText = useRef('');
  const voice = useRef<SpeechSynthesisVoice | null>(null);
  const studioRef = useRef(false);
  const audio = useRef<HTMLAudioElement | null>(null);
  const gap = useRef(0);
  // Bumped whenever speech starts or is cut off, so callbacks from an older
  // utterance (Chrome fires them after cancel) are ignored.
  const speechId = useRef(0);

  // Suggestions name the brand once the project status has loaded.
  useEffect(() => {
    setSuggestions(nextSuggestions(persona, brand, '', asked.current));
  }, [brand, persona]);

  // Studio voices when the server has an ElevenLabs key.
  useEffect(() => {
    let cancelled = false;
    fetch('/api/tts/status')
      .then((res) => (res.ok ? res.json() : { available: false }))
      .then((data: { available?: boolean }) => {
        if (cancelled) return;
        studioRef.current = Boolean(data.available);
        setStudio(Boolean(data.available));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  // Voices load asynchronously in most browsers.
  useEffect(() => {
    if (!('speechSynthesis' in window)) return undefined;
    const load = () => {
      voice.current = pickVoice(window.speechSynthesis.getVoices(), persona);
    };
    load();
    window.speechSynthesis.addEventListener('voiceschanged', load);
    return () => window.speechSynthesis.removeEventListener('voiceschanged', load);
  }, [persona]);

  const listen = useCallback(() => {
    if (!live.current || mutedRef.current || busy.current || !recognition.current) return;
    setActivity('listening');
    try {
      recognition.current.start();
    } catch {
      // Already started; nothing to do.
    }
  }, []);

  const finish = useCallback((id: number, then?: () => void) => {
    if (id !== speechId.current) return;
    busy.current = false;
    if (!live.current) return;
    setActivity('idle');
    then?.();
  }, []);

  // The browser's own voice: sentence by sentence, with short breaths between
  // them and a little movement in pitch and pace so it does not drone.
  const speakBrowser = useCallback(
    (text: string, id: number, then?: () => void) => {
      if (!('speechSynthesis' in window)) {
        finish(id, then);
        return;
      }
      const synth = window.speechSynthesis;
      synth.cancel();
      if (!tipSeen() && (!voice.current || naturalness(voice.current) < 2)) setTip(true);
      const { pitch, rate } = voiceTuning(persona);
      const parts = chunks(text);
      const sayPart = (index: number) => {
        if (!live.current || id !== speechId.current) return;
        if (index >= parts.length) {
          finish(id, then);
          return;
        }
        const part = parts[index];
        const utterance = new SpeechSynthesisUtterance(part);
        if (voice.current) {
          utterance.voice = voice.current;
          utterance.lang = voice.current.lang;
        } else {
          utterance.lang = personaLang(persona);
        }
        utterance.pitch = pitch + ((index % 3) - 1) * 0.03;
        utterance.rate = rate + (index % 2 ? 0.03 : -0.02) - (part.endsWith('?') ? 0.02 : 0);
        utterance.onend = () => {
          const pause = part.endsWith('?') ? 320 : part.endsWith('!') ? 220 : 180 + (part.length % 5) * 30;
          gap.current = window.setTimeout(() => sayPart(index + 1), pause);
        };
        utterance.onerror = () => finish(id, then);
        synth.speak(utterance);
      };
      sayPart(0);
    },
    [finish, persona],
  );

  const speak = useCallback(
    (text: string, then?: () => void) => {
      speechId.current += 1;
      const id = speechId.current;
      busy.current = true;
      setActivity('speaking');
      setSaid(text);
      if (!studioRef.current) {
        speakBrowser(text, id, then);
        return;
      }
      // Studio voice from the server; fall back to the browser on any failure.
      fetch('/api/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, voice: voiceSlot(persona) }),
      })
        .then((res) => {
          if (!res.ok) throw new Error(String(res.status));
          return res.blob();
        })
        .then((blob) => {
          if (!live.current || id !== speechId.current) return;
          const url = URL.createObjectURL(blob);
          const player = new Audio(url);
          audio.current = player;
          const done = () => {
            URL.revokeObjectURL(url);
            audio.current = null;
            finish(id, then);
          };
          player.onended = done;
          player.onerror = done;
          return player.play();
        })
        .catch(() => {
          if (live.current && id === speechId.current) speakBrowser(text, id, then);
        });
    },
    [finish, persona, speakBrowser],
  );

  const stopSpeaking = useCallback(() => {
    speechId.current += 1;
    window.clearTimeout(gap.current);
    audio.current?.pause();
    audio.current = null;
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  }, []);

  const send = useCallback(
    async (message: string) => {
      const text = message.trim();
      if (!text || !live.current) return;
      window.clearTimeout(silence.current);
      finalText.current = '';
      stopSpeaking();
      busy.current = true;
      recognition.current?.abort();
      setHeard(text);
      setActivity('thinking');
      asked.current.add(text.toLowerCase());
      try {
        const res = await postJson<CallResponse>(
          `/api/personas/${encodeURIComponent(persona.id)}/call`,
          { turns: turnsRef.current, message: text, chat_id: chatIdRef.current },
        );
        if (!live.current) return;
        turnsRef.current = res.turns;
        chatIdRef.current = res.chat_id;
        onReply(res);
        const spoken = res.spoken || res.reply;
        setSuggestions(nextSuggestions(persona, brand, spoken, asked.current));
        speak(spoken, listen);
      } catch {
        busy.current = false;
        if (!live.current) return;
        setNotice('That did not go through. Say it again, or type it.');
        setActivity('idle');
        listen();
      }
    },
    [brand, listen, onReply, persona, speak, stopSpeaking],
  );

  // The recognizer is set up once; it reaches the latest send through a ref.
  const sendRef = useRef(send);
  sendRef.current = send;

  // Set up recognition once.
  useEffect(() => {
    if (!Ctor) return undefined;
    const rec = new Ctor();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = personaLang(persona).startsWith('en-GB') ? 'en-GB' : 'en-US';
    rec.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        if (result.isFinal) finalText.current += `${result[0].transcript} `;
        else interim += result[0].transcript;
      }
      const sofar = `${finalText.current}${interim}`.trim();
      setHeard(sofar);
      setNotice(null);
      // Send once you pause: a short wait after a finished phrase, a little
      // longer while the browser is still guessing.
      window.clearTimeout(silence.current);
      silence.current = window.setTimeout(() => void sendRef.current(sofar), interim ? 1200 : 800);
    };
    rec.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        setNotice('Microphone access is blocked. Allow it in the address bar, or type instead.');
        setTyping(true);
        mutedRef.current = true;
        setMuted(true);
      } else if (event.error === 'audio-capture') {
        setNotice('No microphone was found. Type instead.');
        setTyping(true);
      }
    };
    // Chrome ends continuous recognition after a quiet spell; pick it back up.
    rec.onend = () => {
      if (live.current && !busy.current && !mutedRef.current) {
        window.setTimeout(listen, 250);
      } else if (!busy.current) {
        setActivity('idle');
      }
    };
    recognition.current = rec;
    return () => {
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      rec.abort();
      recognition.current = null;
    };
  }, [Ctor, listen, persona]);

  // Ring, then pick up with a hello.
  useEffect(() => {
    const stopTone = ringTone();
    const timer = window.setTimeout(() => {
      stopTone();
      if (!live.current) return;
      setPhase('connected');
      speak(GREETINGS[hash(persona.id) % GREETINGS.length](firstName), listen);
    }, 1600);
    return () => {
      window.clearTimeout(timer);
      stopTone();
    };
    // Runs once per call; speak and listen are stable for a given persona.
  }, []);

  useEffect(() => {
    if (phase !== 'connected') return undefined;
    const tick = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(tick);
  }, [phase]);

  const hangUp = useCallback(() => {
    live.current = false;
    window.clearTimeout(silence.current);
    recognition.current?.abort();
    stopSpeaking();
    onClose();
  }, [onClose, stopSpeaking]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') hangUp();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [hangUp]);

  // Leaving the page ends the call.
  useEffect(
    () => () => {
      live.current = false;
      recognition.current?.abort();
      window.clearTimeout(gap.current);
      audio.current?.pause();
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    },
    [],
  );

  function toggleMute() {
    const next = !muted;
    mutedRef.current = next;
    setMuted(next);
    if (next) {
      window.clearTimeout(silence.current);
      recognition.current?.abort();
      if (!busy.current) setActivity('idle');
    } else {
      setNotice(null);
      listen();
    }
  }

  function submitTyped(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy.current) return;
    setDraft('');
    void send(text);
  }

  const status =
    phase === 'ringing'
      ? `Calling ${persona.name}…`
      : activity === 'speaking'
        ? `${firstName} is speaking`
        : activity === 'thinking'
          ? `${firstName} is thinking…`
          : activity === 'listening'
            ? 'Listening…'
            : muted
              ? 'You are muted'
              : 'Connected';

  // Portalled to <body> so no animated page container can box it in.
  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Call with ${persona.name}`}
      className="fixed inset-0 z-[70] flex min-h-[100dvh] flex-col items-center justify-between overflow-y-auto bg-[radial-gradient(120%_80%_at_50%_20%,#4a3020_0%,#24150b_55%,#140b05_100%)] px-4 py-8 text-paper-white"
    >
      <style>{`
        @keyframes call-ring { 0% { transform: scale(0.85); opacity: 0.9; } 100% { transform: scale(1.35); opacity: 0; } }
        @keyframes call-speak { 0%, 100% { transform: scale(1); opacity: 0.9; } 50% { transform: scale(1.08); opacity: 0.4; } }
        @keyframes call-listen { 0%, 100% { transform: scale(1); opacity: 0.5; } 50% { transform: scale(1.04); opacity: 0.9; } }
        @keyframes call-think { to { transform: rotate(360deg); } }
        @media (prefers-reduced-motion: no-preference) {
          .call-ring { animation: call-ring 1.5s ease-out infinite; }
          .call-speak { animation: call-speak 0.9s ease-in-out infinite; }
          .call-listen { animation: call-listen 2.4s ease-in-out infinite; }
          .call-think { animation: call-think 6s linear infinite; }
        }
      `}</style>

      <div className="flex flex-col items-center gap-2 text-center">
        <span className="font-display text-[11px] tracking-[0.3em] text-gilt-soft uppercase">
          {phase === 'ringing' ? 'Voice call' : clock(seconds)}
        </span>
        <h2 className="font-display text-[30px] leading-[1.1] tracking-[0.05em] text-paper-white md:text-[38px]">
          {persona.name}
        </h2>
        <span className="text-[17px] italic text-paper-white/70">
          {[persona.occupation, typeof persona.age === 'number' ? String(persona.age) : null]
            .filter(Boolean)
            .join(', ')}
        </span>
      </div>

      <div className="flex flex-col items-center gap-5">
        <Monogram name={persona.name} activity={activity} ringing={phase === 'ringing'} />
        <span className="font-display text-[12px] tracking-[0.22em] text-gilt-soft uppercase" aria-live="polite">
          {status}
        </span>
      </div>

      {/* Live captions: what you said, and what they said back. */}
      <div className="flex w-full max-w-[640px] flex-col gap-3 text-center" aria-live="polite">
        {heard ? (
          <p className="text-[17px] text-paper-white/60">
            <span className="font-display text-[10px] tracking-[0.2em] uppercase">You </span>
            {heard}
          </p>
        ) : null}
        {said && phase === 'connected' ? (
          <p className="text-[21px] italic leading-[1.4] text-paper-white">“{said}”</p>
        ) : null}
        {notice ? <p className="text-[15px] text-[#f0c987]">{notice}</p> : null}
        {phase === 'connected' && suggestions.length > 0 ? (
          <div className="flex flex-col items-center gap-2 pt-1">
            <span className="font-display text-[10px] tracking-[0.22em] text-gilt-soft uppercase">
              Try asking
            </span>
            <div className="flex flex-wrap justify-center gap-2">
              {suggestions.map((question) => (
                <button
                  key={question}
                  type="button"
                  disabled={activity === 'thinking'}
                  onClick={() => void send(question)}
                  className="rounded-[18px] border border-gilt/40 bg-[rgba(255,250,240,0.07)] px-4 py-2 text-left text-[16px] leading-[1.25] text-paper-white/90 transition-colors hover:border-gilt hover:bg-[rgba(201,162,92,0.18)] disabled:opacity-40"
                >
                  {question}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {tip && !studio ? (
          <div className="mx-auto flex max-w-[560px] items-start gap-3 rounded-[16px] border border-gilt/40 bg-[rgba(255,250,240,0.06)] p-3 text-left text-[14px] leading-[1.4] text-paper-white/80">
            <Lightbulb size={18} className="mt-0.5 shrink-0 text-gilt" aria-hidden="true" />
            <p className="flex-1">
              For a more human voice on a Mac, open System Settings → Accessibility → Spoken
              Content → System voice → Manage Voices and download a Premium or Enhanced English
              voice, then reload. For studio-quality voices, add an <code>ELEVENLABS_API_KEY</code>{' '}
              to the <code>.env</code> file and restart Agora.
            </p>
            <button
              type="button"
              aria-label="Dismiss tip"
              onClick={() => {
                markTipSeen();
                setTip(false);
              }}
              className="shrink-0 text-paper-white/60 hover:text-paper-white"
            >
              <X size={16} />
            </button>
          </div>
        ) : null}
        {typing ? (
          <form onSubmit={submitTyped} className="mx-auto flex w-full max-w-[520px] gap-2 pt-1">
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={`Say something to ${firstName}`}
              aria-label={`Message ${firstName}`}
              disabled={phase === 'ringing' || activity === 'thinking'}
              className="min-w-0 flex-1 rounded-[50px] border border-gilt/50 bg-[rgba(255,250,240,0.08)] px-5 py-3 text-[17px] text-paper-white placeholder:text-paper-white/40 focus:outline-none focus-visible:border-gilt"
            />
            <button
              type="submit"
              disabled={!draft.trim() || phase === 'ringing' || activity === 'thinking'}
              className="rounded-full bg-gilt px-5 font-display text-[11px] tracking-[0.14em] text-ink-black uppercase disabled:opacity-40"
            >
              Say
            </button>
          </form>
        ) : null}
      </div>

      <div className="flex items-center gap-6 pt-4">
        {Ctor ? (
          <button
            type="button"
            onClick={toggleMute}
            aria-pressed={muted}
            aria-label={muted ? 'Unmute' : 'Mute'}
            className={cn(
              'flex h-14 w-14 items-center justify-center rounded-[50%] border border-paper-white/30 transition-colors',
              muted ? 'bg-paper-white text-ink-black' : 'bg-paper-white/10 hover:bg-paper-white/20',
            )}
          >
            {muted ? <MicOff size={22} /> : <Mic size={22} />}
          </button>
        ) : null}
        <button
          type="button"
          onClick={hangUp}
          aria-label="Hang up"
          className="flex h-16 w-16 items-center justify-center rounded-full bg-[#a63a2a] text-paper-white shadow-[0_8px_24px_-8px_rgba(166,58,42,0.8)] hover:brightness-110"
        >
          <PhoneOff size={24} />
        </button>
        <button
          type="button"
          onClick={() => setTyping((t) => !t)}
          aria-pressed={typing}
          aria-label="Type instead"
          className={cn(
            'flex h-14 w-14 items-center justify-center rounded-[50%] border border-paper-white/30 transition-colors',
            typing ? 'bg-paper-white text-ink-black' : 'bg-paper-white/10 hover:bg-paper-white/20',
          )}
        >
          <Keyboard size={22} />
        </button>
      </div>
    </div>,
    document.body,
  );
}
