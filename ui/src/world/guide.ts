// The guide you were matched with at the oracle, remembered in this browser
// only. Storage can be missing (private windows), so every access is guarded.

import { useEffect, useState } from 'react';
import type { SceneKind } from './rooms';

const KEY = 'agora.guide';
const EVENT = 'agora-guide-change';

function read(): SceneKind | null {
  try {
    return (window.localStorage.getItem(KEY) as SceneKind | null) ?? null;
  } catch {
    return null;
  }
}

export function setGuide(id: SceneKind | null): void {
  try {
    if (id) window.localStorage.setItem(KEY, id);
    else window.localStorage.removeItem(KEY);
  } catch {
    // Not remembered; the choice still applies for this visit via the event.
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: id }));
}

export function useGuide(): SceneKind | null {
  const [guide, setState] = useState<SceneKind | null>(read);
  useEffect(() => {
    const onChange = (event: Event) => setState((event as CustomEvent<SceneKind | null>).detail);
    window.addEventListener(EVENT, onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  return guide;
}
