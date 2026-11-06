// Everything someone in the square can be holding, and the words in a profile
// that earn it. Woodcut-style objects come from game-icons.net (CC BY 3.0,
// bundled offline in propIcons.ts); a few animated ones are drawn by hand in
// humanFigure.tsx and keep their drawing.
//
// Each entry is matched against a person's own words (hobbies first, then
// likes, habits and work), so the nurse who gardens holds a flower pot and the
// retired mechanic with the Saturday paper holds the newspaper.

import type { HandItem } from './personaItems';

export interface PropEntry {
  key: string;
  /** What it says about them, in plain words ("tennis", "their garden"). */
  label: string;
  /** Profile words that earn this prop. */
  match: RegExp;
  /** A game-icons name, drawn in ``color``. */
  icon?: string;
  /** Or one of the hand-drawn, animated props. */
  drawn?: HandItem;
  color?: string;
  /** Work props come from the job, not a hobby; they rank below hobbies. */
  work?: boolean;
}

export const PROPS: PropEntry[] = [
  // Sport and movement.
  { key: 'football', label: 'football', match: /football|soccer|five-a-side|5-a-side|sunday league/, drawn: 'football' },
  { key: 'american-football', label: 'American football', match: /\bnfl\b|american football|tailgat/, icon: 'american-football-ball', color: '#7a4a2a' },
  { key: 'basketball', label: 'basketball', match: /basketball|\bnba\b|netball/, icon: 'basketball-ball', color: '#c8692f' },
  { key: 'tennis', label: 'tennis', match: /tennis|padel|squash|badminton/, icon: 'tennis-racket', color: '#2f6f5a' },
  { key: 'running', label: 'running', match: /running|marathon|parkrun|\b5k\b|\b10k\b|jogging|half-marathon/, icon: 'running-shoe', color: '#d0533f' },
  { key: 'gym', label: 'the gym', match: /\bgym\b|weightlifting|weights|crossfit|strength training|workouts?\b/, icon: 'weight-lifting-up', color: '#3a3f49' },
  { key: 'yoga', label: 'yoga', match: /yoga|pilates|meditat|mindfulness|stretching/, icon: 'meditation', color: '#7d5ba6' },
  { key: 'cycling', label: 'cycling', match: /cycling|cyclist|\bbike\b|biking|bicycle|peloton/, icon: 'dutch-bike', color: '#24466b' },
  { key: 'hiking', label: 'hiking', match: /hiking|hikes|trail|camping|outdoors|backpacking/, icon: 'camping-tent', color: '#4f7a3a' },
  { key: 'climbing', label: 'climbing', match: /climbing|bouldering/, icon: 'carabiner', color: '#c9a227' },
  { key: 'swimming', label: 'swimming', match: /swimming|swimmer|\bswims?\b|lido/, icon: 'swimfins', color: '#2e7fb8' },
  { key: 'fishing', label: 'fishing', match: /fishing|angling/, icon: 'fishing-pole', color: '#6b4a32' },
  { key: 'golf', label: 'golf', match: /\bgolf/, icon: 'golf-flag', color: '#3f7d3a' },
  { key: 'skating', label: 'skating', match: /skating|roller ?derby|ice rink/, icon: 'roller-skate', color: '#c94f7c' },
  { key: 'surfing', label: 'surfing', match: /surf/, icon: 'surf-board', color: '#2e8fa6' },
  { key: 'dancing', label: 'dancing', match: /danc|ballet|salsa|zumba/, icon: 'ballerina-shoes', color: '#d17a8f' },
  { key: 'bowling', label: 'bowling', match: /bowling/, icon: 'bowling-pin', color: '#b8323a' },
  { key: 'boxing', label: 'boxing', match: /boxing|kickboxing|martial arts|\bmma\b/, icon: 'boxing-glove', color: '#b8323a' },
  { key: 'baseball', label: 'baseball', match: /baseball|softball|little league/, icon: 'baseball-glove', color: '#8a5a32' },
  { key: 'coaching', label: 'coaching', match: /coach(es|ing)? (a |the |his |her |their )?(kids|youth|team|league)|referee/, icon: 'whistle', color: '#3a3f49' },
  { key: 'sports-fan', label: 'match days', match: /season ticket|match day|sports talk|fan of the|supporter|watching (the )?(game|match)/, icon: 'trophy', color: '#c9a227' },

  // Making and doing.
  { key: 'cooking', label: 'cooking', match: /cook(ing|s)\b|recipes?|meal prep|slow cooker|home-cooked|chef|soup/, icon: 'cooking-pot', color: '#5a5f68' },
  { key: 'baking', label: 'baking', match: /baking|bakes|sourdough|cakes?\b|pastr/, icon: 'cupcake', color: '#d1849a' },
  { key: 'gardening', label: 'their garden', match: /garden|allotment|houseplants?|plants\b|growing (veg|tomatoes)/, icon: 'flower-pot', color: '#b0654b' },
  { key: 'painting', label: 'painting', match: /painting|watercolou?r|sketch|drawing|illustrat|\bart (class|studio)/, icon: 'paint-brush', color: '#c9a227' },
  { key: 'knitting', label: 'knitting', match: /knit|crochet|yarn/, icon: 'yarn', color: '#c94f7c' },
  { key: 'sewing', label: 'sewing', match: /sewing|quilt|dressmak|tailor/, icon: 'sewing-needle', color: '#5a5f68' },
  { key: 'diy', label: 'DIY', match: /\bdiy\b|woodwork|carpentry|restor(es|ing) (old |furniture)|home improvement|fix(es|ing) things/, icon: 'hammer-nails', color: '#6b4a32' },
  { key: 'cars', label: 'cars', match: /\bcars?\b|car shows|classic car|tinker|motorbike|motorcycle/, icon: 'mighty-spanner', color: '#5a5f68' },
  { key: 'photography', label: 'photography', match: /photograph|camera|film photos|photo walks?/, drawn: 'camera' },
  { key: 'video', label: 'making videos', match: /vlog|filming|video editing|youtube channel|tiktok creator|content creat/, icon: 'video-camera', color: '#3a3f49' },
  { key: 'writing', label: 'writing', match: /journal|poetry|writing (a|her|his|their)|blog(s|ging)?\b|novelist/, icon: 'fountain-pen', color: '#24466b' },

  // Music and games.
  { key: 'guitar', label: 'guitar', match: /guitar|\bband\b|ukulele/, icon: 'guitar', color: '#8a5a32' },
  { key: 'piano', label: 'piano', match: /piano|keyboard lessons|synth/, icon: 'musical-keyboard', color: '#2d3036' },
  { key: 'singing', label: 'singing', match: /\bsing(s|ing)\b|choir|karaoke|open mic/, icon: 'microphone', color: '#3a3f49' },
  { key: 'vinyl', label: 'records', match: /vinyl|record (shop|collection)|\bdj\b/, icon: 'musical-notes', color: '#2d3036' },
  { key: 'gaming', label: 'gaming', match: /gaming|video games?|xbox|playstation|nintendo|twitch|esports|\bconsole\b/, drawn: 'controller' },
  { key: 'chess', label: 'chess and board games', match: /chess|board games?|tabletop|puzzles?|crossword/, icon: 'chess-knight', color: '#2d3036' },

  // Reading, watching, listening.
  { key: 'reading', label: 'reading', match: /novels?|reading|book club|\bbooks\b|library|kindle/, drawn: 'book' },
  { key: 'newspaper', label: 'the paper', match: /newspaper|\(print\)|post-gazette|the times|local paper|gazette|crossword/, icon: 'newspaper', color: '#4a4f58' },
  { key: 'film', label: 'films', match: /cinema|films?\b|movie nights?|netflix|binge/, icon: 'film-projector', color: '#3a3f49' },

  // Everyday life.
  { key: 'coffee', label: 'coffee', match: /coffee|latte|espresso|café|cafe\b|barista/, drawn: 'cup' },
  { key: 'tea', label: 'tea', match: /\btea\b|matcha|chai/, icon: 'coffee-mug', color: '#7a8f6a' },
  { key: 'wine', label: 'wine', match: /\bwine\b|vineyard|sommelier/, icon: 'wine-glass', color: '#7a2a3a' },
  { key: 'beer', label: 'the pub', match: /craft beer|\bpub\b|brewer/, icon: 'beer-stein', color: '#b07a2a' },
  { key: 'travel', label: 'travel', match: /travel|trips? abroad|holidays?|city breaks?|backpack/, icon: 'rolling-suitcase', color: '#24466b' },
  { key: 'shopping', label: 'shopping', match: /thrift|vintage|fashion|shopping|outfits?|sneaker/, icon: 'shopping-bag', color: '#b0654b' },
  { key: 'beauty', label: 'make-up', match: /make-?up|skincare|skin care|beauty routine|lipstick/, icon: 'lipstick', color: '#b8323a' },
  { key: 'saving', label: 'saving up', match: /budgeting|saving (for|up)|\bdeposit\b|emergency (fund|cushion)|spreadsheet|frugal/, icon: 'piggy-bank', color: '#d17a8f' },
  { key: 'volunteering', label: 'volunteering', match: /volunteer|food pantry|food bank|charity|parish|church/, icon: 'ladle', color: '#5a5f68' },
  { key: 'kids', label: 'the kids', match: /\bkids\b|children|school pickup|soccer parent|school run/, icon: 'school-bag', color: '#c9512f' },
  { key: 'pets', label: 'their cat', match: /\bcats?\b|kitten/, icon: 'cat', color: '#8a6b4c' },
  { key: 'social', label: 'social media', match: /instagram|tiktok|social media|snapchat|influencer/, drawn: 'phone' },
  { key: 'study', label: 'studying', match: /student|studying|exams?|university|college|degree/, icon: 'graduate-cap', color: '#2d3036' },

  // Work, when nothing personal says more.
  { key: 'medicine', label: 'nursing', match: /nurs|doctor|medic|clinic|paramedic|pharmac|hospital/, icon: 'stethoscope', color: '#2e7f86', work: true },
  { key: 'tools', label: 'the trade', match: /electrician|plumb|mechanic|builder|carpenter|technician|contractor/, icon: 'toolbox', color: '#c9512f', work: true },
  { key: 'laptop', label: 'work', match: /developer|engineer|software|product manager|designer|analyst|startup/, drawn: 'laptop', work: true },
  { key: 'tablet', label: 'work', match: /product|ux|app\b|apps\b|fintech|digital/, icon: 'tablet', color: '#3a3f49', work: true },
  { key: 'briefcase', label: 'work', match: /lawyer|solicitor|consult|executive|director|finance|banker|account manager/, icon: 'briefcase', color: '#6b4a32', work: true },
  { key: 'calculator', label: 'work', match: /billing|accountant|bookkeep|payroll|claims|insurance/, icon: 'calculator', color: '#3a3f49', work: true },
  { key: 'teaching', label: 'teaching', match: /teacher|lecturer|tutor|librarian/, icon: 'pencil', color: '#c9a227', work: true },
  { key: 'driving', label: 'driving', match: /driver|courier|delivery rider|trucker|taxi|uber/, icon: 'car-key', color: '#3a3f49', work: true },
  { key: 'logistics', label: 'work', match: /warehouse|logistics|dispatch|stock/, icon: 'cardboard-box', color: '#b08a5a', work: true },
  { key: 'notebook', label: 'notes', match: /research|strateg|planner|writer/, drawn: 'notebook', work: true },
];

/** The company's own product, by category; given to at most two people. */
export const BRAND_PROPS: Record<string, PropEntry> = {
  food: { key: 'brand-food', label: 'a burger', match: /burger|fast food|fast-food|drive-thru|quick-service|fries|takeaway/, drawn: 'burger' },
  drinks: { key: 'brand-drinks', label: 'a can', match: /soda|cola|soft drink|fizzy|energy drink|\bcans?\b/, drawn: 'can' },
  coffee: { key: 'brand-coffee', label: 'a coffee', match: /coffee|latte|café|cafe/, drawn: 'cup' },
  beauty: { key: 'brand-beauty', label: 'their compact', match: /make-?up|skincare|beauty|cosmetic/, drawn: 'compact' },
  sport: { key: 'brand-sport', label: 'trainers', match: /trainers|sneakers|running|gym/, icon: 'running-shoe', color: '#2d3036' },
  tech: { key: 'brand-tech', label: 'their phone', match: /phone|gadget|laptop|device/, drawn: 'phone' },
  retail: { key: 'brand-retail', label: 'shopping', match: /shopping|store|haul/, icon: 'shopping-bag', color: '#24466b' },
};

/** Props for anyone the profile says little about, in the order they're handed out. */
export const NEUTRAL: string[] = ['newspaper', 'tea', 'reading', 'tablet', 'film', 'travel', 'chess', 'writing'];

export const PROPS_BY_KEY: Record<string, PropEntry> = Object.fromEntries(
  [...PROPS, ...Object.values(BRAND_PROPS)].map((p) => [p.key, p]),
);

/** Every game-icons name in use, for the bundling script and its check. */
export const ICON_NAMES: string[] = [
  ...new Set([...PROPS, ...Object.values(BRAND_PROPS)].map((p) => p.icon).filter((n): n is string => Boolean(n))),
];
