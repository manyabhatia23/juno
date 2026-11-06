// What a person carries, wears and has with them in the square, read from
// their own profile (likes, hobbies, habits, media) and the company's
// category. The point is recognition: the five-a-side player holds a
// football, the podcast listener wears headphones, the dog owner has the dog.
// Everything is decided in code from the profile, so it never needs a model.
// Across the square, ``assignItems`` makes sure no two people hold the same
// thing and that only one or two hold the company's product.

import { BRAND_PROPS, NEUTRAL, PROPS, PROPS_BY_KEY, type PropEntry } from './propCatalog';


export type HandItem =
  | 'phone'
  | 'can'
  | 'cup'
  | 'book'
  | 'laptop'
  | 'notebook'
  | 'football'
  | 'camera'
  | 'burger'
  | 'controller'
  | 'compact'
  | 'bottle'
  | 'icon'
  | 'brand'
  | 'brandsip'
  | 'none';
/** The company's own product, drawn in its colours, held as the main item. */
export type BrandItem =
  | 'box'
  | 'fries'
  | 'soda'
  | 'sundae'
  | 'bag'
  | 'can'
  | 'glassbottle'
  | 'coffee'
  | 'iced'
  | 'vacuum'
  | 'phone'
  | 'compact'
  | 'lipstick'
  | 'bottle'
  | 'shopper';
export type SideItem = 'burger' | 'can' | 'cup' | 'none';
export type FloorItem = 'dog' | 'skateboard' | 'shopping' | 'pram' | 'none';
export type Accessory = 'headphones' | 'cap' | 'beanie' | 'scarf' | 'none';

export type Category = 'food' | 'drinks' | 'coffee' | 'beauty' | 'sport' | 'tech' | 'retail' | 'other';

export interface Items {
  hand: HandItem | null; // null: no hobby or brand item, keep the job-based prop
  /** The catalogue key of their main prop (see propCatalog.ts), when chosen. */
  prop?: string;
  side: SideItem;
  floor: FloorItem;
  accessory: Accessory;
  /** Short labels for what we picked, in the person's terms ("football", "their dog"). */
  interests: string[];
  /** The company's product in their hands, and its colours. */
  brand?: { item: BrandItem; a: string; b: string };
  /** Their hobby as a second prop, beside them or leaning on the bench. */
  second?: string;
  /** Brand-coloured trainers, for sportswear companies. */
  shoes?: string;
}

const BRANDS: Array<[RegExp, Category]> = [
  [/mcdonald|burger king|kfc|subway|wendy|taco bell|domino|pizza hut|chick-fil-a|five guys|nando|chipotle|greggs|shake shack|jersey mike/i, 'food'],
  [/coca|coke|pepsi|sprite|fanta|red bull|monster|dr pepper|7up|lucozade|gatorade|heineken|budweiser|guinness/i, 'drinks'],
  [/starbucks|costa|dunkin|nespresso|pret|tim horton|blue bottle|lavazza/i, 'coffee'],
  [/\brhode\b|e\.?l\.?f\b|sephora|l'?or[eé]al|glossier|maybelline|fenty|nivea|dove|clinique|est[eé]e|rare beauty|the ordinary|lush/i, 'beauty'],
  [/nike|adidas|puma|under armour|lululemon|reebok|asics|new balance|gymshark|decathlon/i, 'sport'],
  [/apple|samsung|google|sony|dyson|microsoft|xiaomi|huawei|oneplus|nintendo|playstation|xbox/i, 'tech'],
  [/amazon|ikea|zara|h&m|uniqlo|primark|walmart|target|tesco|asos|shein/i, 'retail'],
];

const CATEGORY_WORDS: Array<[RegExp, Category]> = [
  [/burger|fast food|fast-food|quick-service|qsr|restaurant|diner|fries|drive-thru|takeaway|pizza|chicken/i, 'food'],
  [/soda|cola|soft drink|beverage|fizzy|energy drink|beer|drinks brand/i, 'drinks'],
  [/coffee|café|cafe|espresso|latte|barista/i, 'coffee'],
  [/beauty|skincare|skin care|make-?up|cosmetic|fragrance|haircare/i, 'beauty'],
  [/sportswear|trainers|sneakers|athletic|running shoes|activewear|gym wear/i, 'sport'],
  [/smartphone|laptop|gadget|electronics|vacuum|headphones|console/i, 'tech'],
  [/retail|shopping|fashion|clothing|store/i, 'retail'],
];

/** The company's category, from its name first, then from words around it. */
export function categoryOf(company: string | null | undefined, context: string): Category {
  const name = company ?? '';
  for (const [pattern, category] of BRANDS) if (pattern.test(name)) return category;
  for (const [pattern, category] of CATEGORY_WORDS) if (pattern.test(name)) return category;
  for (const [pattern, category] of CATEGORY_WORDS) if (pattern.test(context)) return category;
  return 'other';
}

function text(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(text).join(' \n ');
  if (value && typeof value === 'object') return Object.values(value).map(text).join(' \n ');
  return '';
}

/** Where a person's own interests live in a profile (not what they read). */
export function interestText(profile: Record<string, unknown> | undefined): string {
  if (!profile) return '';
  return text([
    profile.preferences,
    profile.hobbies,
    profile.interests,
    profile.likes,
    profile.behaviors,
    profile.behavior,
    profile.context,
    profile.goals,
  ]).toLowerCase();
}

/** What they read, watch and listen to. */
function mediaText(profile: Record<string, unknown> | undefined): string {
  return text(profile?.media_diet).toLowerCase();
}

const HAND_HOBBIES: Array<[RegExp, HandItem, string]> = [
  [/football|soccer|five-a-side|5-a-side|rugby|basketball|netball/, 'football', 'football'],
  [/gaming|video game|xbox|playstation|nintendo|twitch|esports|console/, 'controller', 'gaming'],
  [/photograph|camera|film photos|photo walk/, 'camera', 'photography'],
  [/gym|workout|running|marathon|cycling|yoga|pilates|fitness|hiking|climbing/, 'bottle', 'fitness'],
  [/make-?up|skincare|skin care|beauty routine/, 'compact', 'beauty'],
  [/novel|reading|book club|books\b|library/, 'book', 'reading'],
];

const FLOOR_HOBBIES: Array<[RegExp, FloorItem, string]> = [
  [/\bdog\b|\bdogs\b|puppy|walks? the dog/, 'dog', 'their dog'],
  [/skate|skateboard/, 'skateboard', 'skating'],
  [/toddler|baby|newborn|pushchair|stroller|buggy|pram/, 'pram', 'the little one'],
  [/thrift|vintage shopping|fashion haul|shopping trips?|shopping with/, 'shopping', 'shopping'],
];

const WORN: Array<[RegExp, Accessory, string]> = [
  [/podcast|spotify|playlist|music|concert|\bgigs?\b|festival|audiobook/, 'headphones', 'music and podcasts'],
  [/baseball cap|\bcap\b|baseball|nba|nfl|match day|season ticket|supporter|fan of/, 'cap', 'match days'],
  [/beanie|woolly hat|skate|snowboard/, 'beanie', ''],
  [/scarf|scarves|knit|cold mornings|winter walks/, 'scarf', ''],
];

const BRAND_ITEM: Record<Category, { hand: HandItem; side: SideItem } | null> = {
  food: { hand: 'burger', side: 'burger' },
  drinks: { hand: 'can', side: 'can' },
  coffee: { hand: 'cup', side: 'cup' },
  beauty: { hand: 'compact', side: 'none' },
  sport: { hand: 'bottle', side: 'none' },
  tech: { hand: 'phone', side: 'none' },
  retail: null,
  other: null,
};

/**
 * Pick what someone has with them. Their own hobby wins the hands; the
 * company's product (a burger box, a can, a coffee) then sits beside them,
 * or in their hands when they have no hand-held hobby.
 */
export function itemsFor(profile: Record<string, unknown> | undefined, category: Category, seed: number): Items {
  const interests = interestText(profile);
  const media = mediaText(profile);
  const labels: string[] = [];
  let hand: HandItem | null = null;
  for (const [pattern, item, label] of HAND_HOBBIES) {
    if (pattern.test(interests) || pattern.test(media)) {
      hand = item;
      labels.push(label);
      break;
    }
  }
  let floor: FloorItem = 'none';
  for (const [pattern, item, label] of FLOOR_HOBBIES) {
    if (pattern.test(interests)) {
      floor = item;
      labels.push(label);
      break;
    }
  }
  let accessory: Accessory = 'none';
  // Media count for headphones only when it is music, not every podcast mention.
  for (const [pattern, item, label] of WORN) {
    if (pattern.test(interests) || (item === 'headphones' && /spotify|music|playlist/.test(media))) {
      accessory = item;
      if (label) labels.push(label);
      break;
    }
  }
  // A football fan with no other headwear sometimes wears a cap.
  if (accessory === 'none' && hand === 'football' && seed % 2 === 0) accessory = 'cap';
  const brand = BRAND_ITEM[category];
  let side: SideItem = 'none';
  if (brand) {
    if (hand === null) hand = brand.hand;
    else side = brand.side;
  }
  return { hand, side, floor, accessory, interests: labels };
}


// ------------------------------------------------------------ the whole square

export interface SquarePerson {
  id: string;
  profile?: Record<string, unknown>;
  occupation?: string | null;
}

function occupationText(person: SquarePerson): string {
  const occ = person.profile?.occupation;
  return text([person.occupation ?? '', occ]).toLowerCase();
}

/** Where to look for each kind of clue, strongest first. */
function fields(profile: Record<string, unknown> | undefined): Array<[string, number]> {
  if (!profile) return [];
  const prefs = profile.preferences as Record<string, unknown> | undefined;
  return [
    [text(profile.hobbies).toLowerCase(), 4],
    [text(profile.appearance).toLowerCase(), 3],
    [text(prefs?.likes ?? profile.likes ?? profile.interests).toLowerCase(), 2.5],
    [text([profile.behaviors, profile.behavior, profile.context]).toLowerCase(), 1.5],
    [text([profile.goals, profile.media_diet]).toLowerCase(), 1],
  ];
}

/** Every prop someone's own words earn, best first, with how strongly. */
export function propCandidates(person: SquarePerson): Array<{ key: string; score: number }> {
  const found: Array<{ key: string; score: number }> = [];
  const where = fields(person.profile);
  const job = occupationText(person);
  PROPS.forEach((entry: PropEntry, order) => {
    let score = 0;
    if (entry.work) {
      if (entry.match.test(job)) score = 0.8;
    } else {
      for (const [words, weight] of where) {
        if (words && entry.match.test(words)) {
          score = Math.max(score, weight);
        }
      }
    }
    // Earlier catalogue entries are more specific; a tiny tie-break keeps it stable.
    if (score > 0) found.push({ key: entry.key, score: score - order * 0.0001 });
  });
  return found.sort((a, b) => b.score - a.score);
}

function brandMentions(person: SquarePerson, category: Category): number {
  const entry = BRAND_PROPS[category];
  if (!entry) return 0;
  const all = text(person.profile).toLowerCase();
  const pattern = new RegExp(entry.match.source, 'g');
  return (all.match(pattern) ?? []).length;
}

/**
 * Hand out props across the whole square. Each person gets the strongest prop
 * their own profile earns that nobody else already has (strongest claims are
 * settled first), so the footballer keeps the ball and the next football fan
 * shows their second interest instead. The company's product goes beside the
 * one or two people who talk about it most, never to everyone.
 */
export function assignItems(people: SquarePerson[], category: Category, seedOf: (id: string) => number): Map<string, Items> {
  const claims = people.flatMap((person) => propCandidates(person).map((c) => ({ id: person.id, ...c })));
  claims.sort((a, b) => b.score - a.score);
  const chosen = new Map<string, string>();
  const taken = new Set<string>();
  for (const claim of claims) {
    if (chosen.has(claim.id) || taken.has(claim.key)) continue;
    chosen.set(claim.id, claim.key);
    taken.add(claim.key);
  }
  // Nothing in their profile we can draw: something neutral nobody else holds.
  for (const person of people) {
    if (chosen.has(person.id)) continue;
    const spare = NEUTRAL.find((key) => !taken.has(key));
    if (spare) {
      chosen.set(person.id, spare);
      taken.add(spare);
    }
  }
  // The product: the (at most) two people who mention the category most.
  const fans = people
    .map((person) => ({ id: person.id, n: brandMentions(person, category) }))
    .filter((p) => p.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, 2)
    .map((p) => p.id);
  const brand = BRAND_PROPS[category];
  const result = new Map<string, Items>();
  for (const person of people) {
    const base = itemsFor(person.profile, 'other', seedOf(person.id));
    const key = chosen.get(person.id);
    const entry = key ? PROPS_BY_KEY[key] : undefined;
    let side: SideItem = 'none';
    if (brand && fans.includes(person.id) && brand.drawn && ['burger', 'can', 'cup'].includes(brand.drawn)) {
      side = brand.drawn as SideItem;
    }
    // A shopping prop already says shopping; don't add bags at their feet too.
    const floor = entry?.key === 'shopping' && base.floor === 'shopping' ? 'none' : base.floor;
    const labels = [entry?.label, ...base.interests.filter((l) => l !== entry?.label && !HAND_LABELS.has(l))]
      .filter((l): l is string => Boolean(l));
    result.set(person.id, {
      hand: entry ? (entry.drawn ?? 'icon') : null,
      prop: entry?.key,
      side,
      floor,
      accessory: base.accessory,
      interests: labels,
    });
  }
  return result;
}

const HAND_LABELS = new Set(HAND_HOBBIES.map(([, , label]) => label));

// The company's product, by category, varied person to person so the square
// isn't five identical burger boxes: a box, fries, a drink, a dessert, a bag.
const BRAND_VARIANTS: Partial<Record<Category, BrandItem[]>> = {
  food: ['box', 'fries', 'soda', 'sundae', 'bag'],
  drinks: ['can', 'glassbottle', 'can', 'soda'],
  coffee: ['coffee', 'iced', 'coffee'],
  tech: ['phone'],
  beauty: ['compact', 'lipstick', 'compact'],
  sport: ['bottle'],
  retail: ['shopper'],
};

const SIP: ReadonlySet<BrandItem> = new Set(['soda', 'can', 'glassbottle', 'coffee', 'iced', 'bottle']);

const DEFAULT_COLOURS: Partial<Record<Category, [string, string]>> = {
  food: ['#d52b1e', '#fdc82f'],
  drinks: ['#d71920', '#ffffff'],
  coffee: ['#00704a', '#f4efe6'],
  tech: ['#2d3036', '#c9ced6'],
  beauty: ['#b8323a', '#f2d4d0'],
  sport: ['#2d3036', '#f1efea'],
  retail: ['#24466b', '#f4efe6'],
};

const PROFILE_WORDS: Record<Category, RegExp> = {
  food: /burger|fries|fast food|drive-?thru|meal|lunch|takeout|takeaway|nugget|breakfast/g,
  drinks: /soda|cola|coke|drink|can\b|fizzy/g,
  coffee: /coffee|latte|espresso|caf[eé]/g,
  beauty: /makeup|skincare|lipstick|beauty|hair/g,
  sport: /trainers|sneakers|running|gym|workout/g,
  tech: /vacuum|cleaning|hair ?dryer|purifier|gadget|device|app\b/g,
  retail: /shopping|store|mall/g,
  other: /$^/g,
};

/** How much a person's profile talks about the brand or what it sells. */
function mentions(profile: Record<string, unknown> | undefined, company: string | null | undefined, category: Category): number {
  if (!profile) return 0;
  const body = JSON.stringify(profile).toLowerCase();
  const name = (company ?? '').toLowerCase().replace(/[^a-z0-9 ]/g, '').trim();
  const own = name ? body.split(name).length - 1 : 0;
  return own * 3 + (body.match(PROFILE_WORDS[category]) ?? []).length;
}

/**
 * Put the company's product in about half the people's hands, in its colours,
 * and move their hobby to a second prop beside them; the rest keep just their
 * hobby. Dyson gets its stick vacuum; a sportswear brand, trainers on the feet.
 */
export function withBrand(
  items: Map<string, Items>,
  order: string[],
  category: Category,
  company: string | null | undefined,
  colours: { a?: string | null; b?: string | null } = {},
  profiles?: Map<string, Record<string, unknown> | undefined>,
): Map<string, Items> {
  let variants = BRAND_VARIANTS[category];
  const dyson = /dyson/i.test(company ?? '');
  if (dyson) variants = ['vacuum', 'vacuum', 'phone'];
  if (!variants) return items;
  const fallback = DEFAULT_COLOURS[category] ?? ['#24466b', '#f4efe6'];
  // Dyson's devices are iron and fuchsia, whatever colour its website uses.
  const a = dyson ? '#c2185b' : colours.a || fallback[0];
  const b = dyson ? '#7d838c' : colours.b || fallback[1];
  // Not everyone carries the product: about half (a bit more for food, where
  // a meal in hand is the point), chosen by who talks about it most.
  const share = category === 'food' || category === 'drinks' || category === 'coffee' ? 0.6 : 0.5;
  const keen = new Set(
    order
      .map((id, i) => ({ id, i, score: mentions(profiles?.get(id), company, category) }))
      .sort((x, y) => y.score - x.score || x.i - y.i)
      .slice(0, Math.max(1, Math.ceil(order.length * share)))
      .map((x) => x.id),
  );
  const out = new Map<string, Items>();
  let given = 0;
  order.forEach((id) => {
    const base = items.get(id);
    if (!base) return;
    if (!keen.has(id)) {
      out.set(id, base);
      return;
    }
    const item = variants![given % variants!.length];
    given += 1;
    // A runner shows it in their shoes, not a trainer floating beside them.
    const runner = base.prop === 'running';
    out.set(id, {
      ...base,
      hand: SIP.has(item) ? 'brandsip' : 'brand',
      brand: { item, a, b },
      second: runner ? undefined : base.prop,
      side: 'none',
      shoes: category === 'sport' ? a : runner ? '#d0533f' : undefined,
    });
  });
  return out;
}
