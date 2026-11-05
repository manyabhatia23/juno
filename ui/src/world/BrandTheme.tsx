// Make the active company's look available to the work made for it: its
// accent colour as --color-brand and a free lookalike of its typeface as
// --font-brand. Only elements inside `.brand-scope` (the deck) use them; the
// app itself keeps its own navy. The look is read from the company's website
// the first time it is needed.

import { useEffect, useRef, useState } from 'react';
import { useBrand, useLearnBrand, useStatus } from '../lib/queries';

const OFF_KEY = 'agora.brand-off';

function readOff(): boolean {
  try {
    return window.localStorage.getItem(OFF_KEY) === '1';
  } catch {
    return false;
  }
}

export function setBrandOff(off: boolean): void {
  try {
    window.localStorage.setItem(OFF_KEY, off ? '1' : '0');
  } catch {
    // Not remembered; still applies for this visit.
  }
  window.dispatchEvent(new CustomEvent('agora-brand-toggle'));
}

export function useBrandOff(): boolean {
  const [off, setOff] = useState(readOff);
  useEffect(() => {
    const onToggle = () => setOff(readOff());
    window.addEventListener('agora-brand-toggle', onToggle);
    return () => window.removeEventListener('agora-brand-toggle', onToggle);
  }, []);
  return off;
}

/** Mount once at the app root. */
export function BrandTheme() {
  const brand = useBrand();
  const learn = useLearnBrand();
  const company = useStatus().data?.company;
  const off = useBrandOff();
  const asked = useRef<string | null>(null);

  // First visit to a company with no stored look: read its website once.
  useEffect(() => {
    if (!company || brand.isLoading || !brand.data) return;
    const empty = Object.keys(brand.data).length === 0;
    if (empty && asked.current !== company && !learn.isPending) {
      asked.current = company;
      learn.mutate(undefined);
    }
  }, [company, brand.isLoading, brand.data, learn]);

  const accent = off ? null : brand.data?.accent_text;
  const font = off ? null : brand.data?.font_match;

  useEffect(() => {
    const root = document.documentElement;
    if (accent) root.style.setProperty('--color-brand', accent);
    else root.style.removeProperty('--color-brand');
    return () => {
      root.style.removeProperty('--color-brand');
    };
  }, [accent]);

  useEffect(() => {
    if (!font) return undefined;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(font).replace(/%20/g, '+')}:wght@400;500;600;700&display=swap`;
    document.head.appendChild(link);
    const root = document.documentElement;
    root.style.setProperty('--font-brand', `'${font}'`);
    root.dataset.brandFont = '';
    return () => {
      link.remove();
      root.style.removeProperty('--font-brand');
      delete root.dataset.brandFont;
    };
  }, [font]);

  return null;
}
