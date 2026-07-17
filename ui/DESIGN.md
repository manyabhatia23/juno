# Agora UI design system: "Portal" (twilight serif editorial)

Source: styles.refero.design Portal style (b9aeb945). Every screen MUST follow this.
Fonts: display serif substitute is Playfair Display (the spec names it as the
approved fallback for Perfectly Nineties); body is Inter. Both via @fontsource.

## Voice
Premium indie-magazine editorial inside a native iOS aesthetic. One dramatic
gradient moment (hero band), then paper-white editorial calm. Serif display
headlines signal craft; Inter does all UI work; exactly ONE chromatic accent.

## Tokens (Tailwind v4 @theme, use verbatim)

```css
@theme {
  --color-signal-blue: #007aff;   /* ONLY chromatic accent: CTAs, active states, links */
  --color-ink-black: #000000;     /* headings, primary borders, button text */
  --color-graphite: #3e3e3e;      /* body text */
  --color-smoke: #636363;         /* muted text, metadata */
  --color-paper-white: #ffffff;   /* card surface */
  --color-ash-mist: #f7f7f7;      /* page canvas, glow rings */

  --font-display: 'Playfair Display', 'DM Serif Display', Georgia, serif;
  --font-sans: 'Inter', -apple-system, 'SF Pro Text', 'Helvetica Neue', sans-serif;

  --text-micro: 10px;      --leading-micro: 1.2;      --tracking-micro: -0.2px;
  --text-caption: 12px;    --leading-caption: 1.2;    --tracking-caption: -0.24px;
  --text-body-sm: 14px;    --leading-body-sm: 1.3;    --tracking-body-sm: -0.28px;
  --text-body: 16px;       --leading-body: 1.35;      --tracking-body: -0.32px;
  --text-heading-sm: 18px; --leading-heading-sm: 1.35;--tracking-heading-sm: -0.36px;
  --text-heading: 36px;    --leading-heading: 1;
  --text-display: 48px;    --leading-display: 1;

  --radius-md: 7px;   --radius-2xl: 16px; --radius-2xl-2: 22px;
  --radius-3xl: 26px; --radius-3xl-2: 30px; --radius-3xl-3: 40px; --radius-full: 50px;

  --shadow-glow: rgb(247, 247, 247) 0px 0px 0px 5px;                 /* primary elevation */
  --shadow-hairline: rgb(247, 247, 247) 0px 0px 0px 1px;
  --shadow-button: rgb(255, 255, 255) 0px 1px 0px 0px inset, rgba(0, 0, 0, 0.15) 0px 0px 0px 1px, rgba(0, 0, 0, 0.06) 0px 3px 2px 0px;
}
```

Dusk gradient (hero only):
`linear-gradient(180deg, #4a7ff2 0%, #7b7ed8 30%, #c98ab5 65%, #e8a87c 100%)`

## Component canon
- Primary pill button: #007aff fill, white text, Inter 600 14px, radius 50px,
  padding 12-14px x 20-24px, --shadow-button.
- Hero pill (on gradient): white fill, black text.
- Ghost pill: transparent, 1.5px black border, black Inter 500 text.
- Floating nav capsule: white, radius 22px, 1px border + 5px ash glow ring,
  8px x 16px padding, floats with 16-24px top margin; brand = gradient circle
  icon + "Agora" wordmark Inter 600 18px; links Inter 500 14px black,
  hover opacity 0.6; active link signal-blue.
- Card: white on #f7f7f7 canvas, radius 22-30px, padding 20px, glow ring
  elevation (NEVER drop shadows).
- Status badge: full pill, Inter 500 12px, padding 4px 10px; neutral = #f7f7f7
  bg; active/PASS = #007aff-tinted (e.g. rgba(0,122,255,.12) bg + #007aff text).
  Verdict mapping: PASS = blue tint, WARN = #f7f7f7 with graphite text,
  BLOCK = 1.5px black border ghost pill with black text. NO red/green/amber.
- Editorial block: reading column 640-720px; H2 serif 36px lh 1.0 black.
- Page: max-width 1200px centered; canvas #f7f7f7; generous section gaps
  (48-80px in-app; the 80-120px spec is for marketing pages).

## Hard rules (from the spec's Don'ts)
1. NO second chromatic accent. Charts and stats render in ink/graphite/smoke
   plus signal-blue for the single highlighted series. No red/green semantics.
2. Serif is display-only at 36px+. Never for body, buttons, labels, captions.
3. Every interactive element is a full pill (radius 50px). Cards 16px minimum,
   prefer 22-30px. Nothing below 7px anywhere.
4. Inter body 14-16px, weights 400/500/600 only, negative tracking per scale.
5. Elevation = 5px #f7f7f7 glow ring or 1px outline. No heavy drop shadows.
6. Black text never sits on the gradient; white text only on the hero band.
7. #007aff never fills large surfaces or backgrounds.

## Agora screen mapping
- Dashboard hero: dusk-gradient band (radius 30px card, not full-bleed),
  serif display title (project/company name), white hero pill CTA
  ("Run pipeline"), stat capsules below on canvas.
- Persona cards: Project Card pattern; name Inter 600 16px, occupation/segment
  smoke 14px; calibration as neutral badges; "Interview" primary pill.
- Chat: message bubbles as white cards (radius 22px) with glow ring; persona
  messages left, moderator/user right with signal-blue tint; input = pill.
- Reports/deliverables/brief: editorial reading column, markdown rendered with
  serif H1/H2 (36px+ only), Inter body; verdict badge in header.
- Social pulse: stat capsules + a single bar/line chart in signal-blue on
  white card; tables per markdown style, hairline borders.
- Loading states: pulsing ash-mist skeletons (radius matches component).

## Library licenses (all permissive, verified choices)
react, react-dom, react-router-dom (MIT); @tanstack/react-query (MIT);
tailwindcss v4 + @tailwindcss/vite (MIT); lucide-react (ISC);
react-markdown + remark-gfm (MIT); recharts (MIT);
@fontsource/inter (OFL), @fontsource/playfair-display (OFL); vite (MIT);
shadcn/ui patterns (MIT) may be adapted with attribution comments.
