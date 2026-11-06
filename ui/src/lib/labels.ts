// Human-facing label helpers. Kinds and criterion names arrive from the backend
// as snake_case or kebab-case identifiers; these functions render them in the
// editorial title case the design system expects.

/** Canonical display labels for deliverable and study kinds. */
export const KIND_LABELS: Record<string, string> = {
  positioning: 'Positioning',
  messaging: 'Messaging',
  icp: 'ICP',
  gtm: 'GTM',
  context_pack: 'Context Pack',
  exec_memo: 'Exec Memo',
  market_sizing: 'Market Sizing',
  competitive_landscape: 'Competitive Landscape',
  swot: 'SWOT',
  pestle: 'PESTLE',
  porter: 'Five Forces',
  ansoff: 'Ansoff Matrix',
  bcg: 'BCG Matrix',
  perceptual_map: 'Perceptual Map',
  brand_audit: 'Brand Audit',
};

// Acronyms that keep upper-case rendering when they appear as a whole word.
const ACRONYMS: Record<string, string> = {
  icp: 'ICP',
  gtm: 'GTM',
  jtbd: 'JTBD',
};

/**
 * Normalize a raw identifier to lower-case words. Accepts hyphen or underscore
 * separators (and camelCase) and returns the constituent words in order.
 */
function toWords(value: string): string[] {
  return value
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .split(/[\s_-]+/)
    .map((word) => word.toLowerCase())
    .filter((word) => word.length > 0);
}

/** Title-case a single word, honoring known acronyms. */
function titleWord(word: string): string {
  return ACRONYMS[word] ?? word.charAt(0).toUpperCase() + word.slice(1);
}

/**
 * Render a deliverable/study kind as its display label. Looks up the canonical
 * table first (tolerant of hyphen or underscore input), then falls back to a
 * title-cased version of the identifier.
 */
export function humanizeKind(kind: string): string {
  const key = kind.trim().toLowerCase().replace(/-/g, '_');
  if (key in KIND_LABELS) {
    return KIND_LABELS[key];
  }
  return toWords(kind).map(titleWord).join(' ');
}

/**
 * Render a gate criterion name (snake_case or kebab-case) as Title Case, with
 * ICP/GTM/JTBD kept in acronym casing.
 */
export function humanizeCriterion(name: string): string {
  return toWords(name).map(titleWord).join(' ');
}

/** Display labels for brief generation modes; raw values never reach the UI. */
const BRIEF_MODE_LABELS: Record<string, string> = {
  deep: 'Deep research',
  standard: 'Standard',
};

/**
 * Render a brief mode identifier ("deep", "standard") as its display label,
 * falling back to Title Case for unknown modes.
 */
export function humanizeBriefMode(mode: string): string {
  const key = mode.trim().toLowerCase();
  return BRIEF_MODE_LABELS[key] ?? toWords(mode).map(titleWord).join(' ');
}

/** "NOT USABLE" → "Not usable yet": gate tiers in sentence case for display. */
export function humanTier(tier: string | null | undefined): string {
  const map: Record<string, string> = {
    'NOT USABLE': 'Not usable yet',
    'HYPOTHESIS ONLY': 'Hypothesis only',
    'DECISION READY': 'Decision ready',
    PASS: 'passed',
    WARN: 'needs a look',
    BLOCK: 'blocked',
  };
  const key = (tier ?? '').trim();
  return map[key] ?? (key ? key.charAt(0) + key.slice(1).toLowerCase() : '');
}
