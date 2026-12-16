// The world: six rooms, one agent keeping each. Every route belongs to exactly
// one room, so the shell can paint the right scene and greet you by name.

import type { LucideIcon } from 'lucide-react';
import { Archive, BookOpen, Crown, Feather, Telescope, Users } from 'lucide-react';

export type SceneKind = 'atrium' | 'library' | 'agora' | 'scriptorium' | 'observatory' | 'archive';

export interface RoomLink {
  label: string;
  to: string;
}

export interface Room {
  id: SceneKind;
  name: string;
  agent: string;
  role: string;
  /** What the room is for, in one word, for the nav and eyebrows. */
  label: string;
  /** One line the agent says when you walk in. */
  greeting: string;
  /** What the room is for, in a sentence, for the atrium doors. */
  purpose: string;
  emblem: LucideIcon;
  /** The pages inside this room; the first is where its door leads. */
  links: RoomLink[];
  /** Route prefixes that belong to the room (beyond its links). */
  prefixes: string[];
  /** False while the agent is still being built. */
  awake: boolean;
}

export const ROOMS: Room[] = [
  {
    id: 'atrium',
    name: "Juno's Atrium",
    agent: 'Juno',
    role: 'Coordinator',
    label: 'Home',
    greeting: 'Welcome in. Tell me what you need, and I will send you to the right hands.',
    purpose: 'Your project at a glance, and the place to set the agents to work.',
    emblem: Crown,
    links: [
      { label: 'Atrium', to: '/' },
      { label: 'Ledger', to: '/ledger' },
      { label: 'Set to work', to: '/run' },
    ],
    prefixes: ['/ledger', '/run'],
    awake: true,
  },
  {
    id: 'library',
    name: "Athena's Library",
    agent: 'Athena',
    role: 'Investigator',
    label: 'Research',
    greeting: 'What do you want changed in the presentation? I can also explain any slide or dig deeper into something.',
    purpose: 'The research as a presentation with charts, plus studies and social listening.',
    emblem: BookOpen,
    links: [
      { label: 'Presentation', to: '/brief' },
      { label: 'Studies', to: '/studies' },
      { label: 'Pulse', to: '/pulse' },
      { label: 'Sources', to: '/sources' },
    ],
    prefixes: ['/brief', '/studies', '/pulse', '/sources'],
    awake: true,
  },
  {
    id: 'agora',
    name: 'The Agora',
    // A place, not an agent: the square where the personas gather.
    agent: 'Agora',
    role: 'Your customers',
    label: 'Customers',
    greeting: 'What would you like to know about your customers? Ask me who they are or what they think of an idea.',
    purpose: 'Meet the personas, talk to them, and hold a round table or reaction wall.',
    emblem: Users,
    links: [
      { label: 'The people', to: '/personas' },
      { label: 'Round table', to: '/panel' },
    ],
    prefixes: ['/personas', '/panel'],
    awake: true,
  },
  {
    id: 'scriptorium',
    name: "Nora's Scriptorium",
    agent: 'Nora',
    role: 'Storyteller',
    label: 'Content',
    greeting: 'I only write in your customers’ own words. Here is what I have collected.',
    purpose: 'The language bank of real customer phrases, and Instagram concepts built from it.',
    emblem: Feather,
    links: [{ label: 'Words and concepts', to: '/scriptorium' }],
    prefixes: ['/scriptorium'],
    awake: true,
  },
  {
    id: 'observatory',
    name: "Vera's Observatory",
    agent: 'Vera',
    role: 'Evaluator',
    label: 'Testing',
    greeting: 'Bring me two ideas and I will tell you which one the people would choose.',
    purpose: 'Quick A/B tests and full experiments across the panel, scored in code.',
    emblem: Telescope,
    links: [
      { label: 'A/B tests', to: '/vera' },
      { label: 'Experiments', to: '/vera/experiments' },
    ],
    prefixes: ['/vera'],
    awake: true,
  },
  {
    id: 'archive',
    name: "Cleo's Archive",
    agent: 'Cleo',
    role: 'Analyst',
    label: 'Reports',
    greeting: 'I bind the finished work for the client: a deck to present, documents to send.',
    purpose: 'The research as a PowerPoint deck, the brief and frameworks as Word documents.',
    emblem: Archive,
    links: [{ label: 'Deliverables', to: '/deliverables' }],
    prefixes: ['/deliverables'],
    awake: true,
  },
];

export function roomFor(pathname: string): Room {
  const match = ROOMS.find((room) =>
    room.prefixes.some((prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)),
  );
  return match ?? ROOMS[0];
}

export function roomById(id: string | null | undefined): Room | undefined {
  return ROOMS.find((room) => room.id === id);
}
