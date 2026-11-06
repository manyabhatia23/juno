// What a person carries, wears and has with them in the square, read from
// their own profile (likes, hobbies, habits, media) and the company's
// category. The point is recognition: the five-a-side player holds a
// football, the podcast listener wears headphones, the dog owner has the dog.
// Everything is decided in code from the profile, so it never needs a model.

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
  | 'none';
export type SideItem = 'burger' | 'can' | 'cup' | 'none';
export type FloorItem = 'dog' | 'skateboard' | 'shopping' | 'pram' | 'none';
export type Accessory = 'headphones' | 'cap' | 'none';

export type Category = 'food' | 'drinks' | 'coffee' | 'beauty' | 'sport' | 'tech' | 'retail' | 'other';

export interface Items {
  hand: HandItem | null; // null: no hobby or brand item, keep the job-based prop
  side: SideItem;
  floor: FloorItem;
  accessory: Accessory;
  /** Short labels for what we picked, in the person's terms ("football", "their dog"). */
  interests: string[];
}

const BRANDS: Array<[RegExp, Category]> = [
  [/mcdonald|burger king|kfc|subway|wendy|taco bell|domino|pizza hut|chick-fil-a|five guys|nando|chipotle|greggs|shake shack|jersey mike/i, 'food'],
  [/coca|coke|pepsi|sprite|fanta|red bull|monster|dr pepper|7up|lucozade|gatorade|heineken|budweiser|guinness/i, 'drinks'],
  [/starbucks|costa|dunkin|nespresso|pret|tim horton|blue bottle|lavazza/i, 'coffee'],
  [/sephora|l'?or[eé]al|glossier|maybelline|fenty|nivea|dove|clinique|est[eé]e|rare beauty|the ordinary|lush/i, 'beauty'],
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
  [/baseball|nba|nfl|match day|season ticket|supporter|fan of/, 'cap', 'match days'],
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
      labels.push(label);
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
