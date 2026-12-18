// What every number, chart and setting in Vera's experiments means, in plain
// business language first and the method underneath. Each entry feeds one eye
// icon, so the page itself can stay quiet. Nothing here is model-written.

export interface Explanation {
  title: string;
  /** What the thing is, for someone who has never run a test. */
  meaning: string;
  /** How Juno works it out, in one or two sentences. */
  computed?: string;
  /** How to read it and what to do with it. */
  reading?: string;
  /** The statistics, kept behind a disclosure for researchers. */
  method?: string;
}

export type Topic =
  | 'archetypes'
  | 'audience_share'
  | 'synthetic_people'
  | 'calibration_gate'
  | 'behaviour_categories'
  | 'price_sensitivity'
  | 'panel'
  | 'audiences'
  | 'frozen_copy'
  | 'verdict'
  | 'kpi'
  | 'delta'
  | 'ci'
  | 'p'
  | 'alpha'
  | 'effect'
  | 'threshold'
  | 'simulated'
  | 'statistical'
  | 'practical'
  | 'design'
  | 'holm'
  | 'exploratory'
  | 'filters'
  | 'chart_bars'
  | 'chart_paired'
  | 'chart_distribution'
  | 'chart_heatmap'
  | 'pairwise'
  | 'profitability'
  | 'cost'
  | 'respondents'
  | 'frozen'
  | 'synthetic'
  | 'sample_experiment'
  | 'objective'
  | 'primary_metric'
  | 'direction'
  | 'values'
  | 'custom_kpi'
  | 'variants'
  | 'images'
  | 'repeats'
  | 'seed'
  | 'audience'
  | 'sample_size'
  | 'calibration'
  | 'angle'
  | 'reuse'
  | 'sessions'
  | 'report';

export const EXPLANATIONS: Record<Topic, Explanation> = {
  verdict: {
    title: 'The verdict',
    meaning:
      'One line on what the experiment found. A winner is a variant whose lead over every other variant is unlikely to be chance. Scoring highest is not the same thing: with a small sample the best score can still be luck.',
    computed:
      'Juno ranks the variants on the primary metric, then checks every pairwise comparison against the alpha you registered. Supported means all of them passed; partly supported means some did; inconclusive means the sample could not tell.',
    reading:
      'Act on a supported winner. Treat partly supported or inconclusive as a lead: either run a bigger sample or test the top two again.',
    method:
      'Decision status comes from the pairwise tests on the primary metric after the Holm correction, with the practical threshold applied when one was set. The verdict never changes with exploratory filters; the registered view is the one that counts.',
  },
  kpi: {
    title: 'Key results',
    meaning:
      'One tile per question the respondents answered. The large number is the best variant’s result: a share for yes-or-no questions, an average score for scales.',
    computed:
      'Shares are the proportion of respondents who said yes. Scores are the mean of their ratings. The primary metric is the one the hypothesis was registered on; the others are secondary.',
    reading:
      'Click a tile to put that metric on the chart below. The badge says whether the lead held up statistically.',
  },
  delta: {
    title: 'Difference against the control',
    meaning:
      'How far the leading variant sits above or below the control, the first variant you entered. Points are percentage points for shares.',
    reading:
      'A difference is only worth acting on when its confidence interval stays on one side of zero and it clears the threshold you set.',
  },
  ci: {
    title: 'Confidence interval',
    meaning:
      'The range the true value would plausibly fall in if the same people were asked again. The thin line on each bar is the interval.',
    computed: 'A 95 percent interval around each estimate, from the number of respondents and how much they disagreed.',
    reading:
      'A narrow interval means the sample pins the value down. A wide one means more respondents are needed before the number can be trusted.',
    method:
      'Wilson intervals for shares; t-based intervals for means. Differences carry their own interval from the pairwise test, so paired designs use the within-person spread.',
  },
  p: {
    title: 'p-value',
    meaning:
      'The chance of seeing a difference at least this large if the variants were really the same. Small is good: it means the gap is hard to explain by luck.',
    computed: 'From the statistical test chosen for the design and the metric, then tightened for the number of comparisons.',
    reading: 'Below the alpha you registered counts as statistically significant. A significant result can still be too small to matter, which is what the practical reading is for.',
    method:
      'Paired designs use McNemar’s test for shares and the paired t-test or Wilcoxon signed-rank test for scores, with Cochran’s Q or Friedman across three or more variants. Independent designs use Fisher’s exact test, the two-proportion z-test, Welch’s t-test or Mann-Whitney U. All pairwise p-values are Holm-corrected.',
  },
  alpha: {
    title: 'Alpha',
    meaning: 'The false-alarm rate you are willing to accept. At 0.05, one result in twenty that looks significant would be a fluke.',
    reading:
      'The alpha you registered is the one the verdict uses. Changing it here is exploratory: a lower alpha is stricter, a higher one is looser.',
  },
  effect: {
    title: 'Effect size',
    meaning: 'How big the difference is in standard units, so results can be compared across experiments regardless of how many people took part.',
    reading: 'Negligible, small, medium and large follow the usual conventions for each measure. A large effect that is not significant usually means the sample was too small.',
    method:
      'Cohen’s h for shares; Cohen’s d or dz for means; Cliff’s delta or rank-biserial r for rank tests; eta squared, epsilon squared, Cramer’s V or Kendall’s W for the omnibus tests.',
  },
  threshold: {
    title: 'Smallest difference that matters',
    meaning:
      'The gap that would actually change a decision. Five percentage points more clicks might be worth a new creative; half a point might not.',
    reading:
      'With a threshold set, the practical reading says whether the interval clears it. Without one, Juno reports significance only.',
  },
  simulated: {
    title: 'Simulated outcome',
    meaning:
      'What the synthetic respondents said, taken at face value. It is a reading of how such people might react, not a measurement of real customers.',
  },
  statistical: {
    title: 'Statistical significance',
    meaning:
      'Whether a difference this large would be unlikely if the variants were really the same.',
    reading: 'Significant means the lead is probably not luck within this sample. It says nothing about whether the lead is big enough to act on.',
  },
  practical: {
    title: 'Practical significance',
    meaning:
      'Whether the difference clears the threshold you said would matter to the business. A result can be significant and still too small to act on.',
  },
  design: {
    title: 'Design',
    meaning:
      'Everyone judges every variant: each respondent sees each variant in its own session, in a shuffled order, so nothing leaks between them. Each person judges one variant: respondents are split evenly across variants, like a classic split test.',
    reading: 'Paired designs need fewer people to detect a difference. Independent designs are closer to how a real feed works.',
    method:
      'Paired designs are analysed within person and use paired tests; independent designs compare groups. Segment balance is kept in the split.',
  },
  holm: {
    title: 'Correction for several comparisons',
    meaning:
      'When several comparisons are made, each p-value is tightened so the chance of a false finding across all of them stays at alpha.',
    method: 'Holm step-down correction across all pairwise comparisons on the metric.',
  },
  exploratory: {
    title: 'Registered and exploratory views',
    meaning:
      'The registered view is the analysis exactly as planned before the run. Any filter, another metric or a changed alpha makes the view exploratory.',
    reading: 'Explore freely, then treat what you find as a lead to test, not a finding. The report keeps the registered view.',
  },
  filters: {
    title: 'Filters',
    meaning:
      'Narrow the dashboard to some variants, one or more segments or ticked respondents. Every number on the page is recomputed from the stored answers.',
    reading: 'Filtered views are labelled exploratory. Back to the registered view restores the plan.',
  },
  chart_bars: {
    title: 'Averages',
    meaning: 'One bar per variant with its 95 percent confidence interval. The highest-performing variant is marked.',
    reading: 'Bars whose intervals overlap heavily are probably not different. Look for a bar whose whole interval sits above another’s.',
  },
  chart_paired: {
    title: 'Per respondent',
    meaning: 'One line per person from their score on one variant to their score on another.',
    reading: 'Lines that mostly slope the same way mean a consistent preference. Lines crossing in both directions mean the variants split people.',
  },
  chart_distribution: {
    title: 'Answers',
    meaning: 'How the answers were spread: how many said yes and no, or how many gave each score.',
    reading: 'Two variants can share an average and still feel different; a split distribution is one that divides people.',
  },
  chart_heatmap: {
    title: 'By segment',
    meaning: 'The same metric per segment and variant, one row per archetype.',
    reading: 'Use it to see whether the overall winner also wins in each group. Small groups swing easily, so read segment cells as exploratory.',
  },
  pairwise: {
    title: 'Pairwise comparisons',
    meaning: 'Every variant against every other: the difference, its interval, the corrected p-value, the effect size and a plain reading.',
    reading: 'The verdict above summarises this table. Open it when you need the exact numbers for a write-up.',
  },
  profitability: {
    title: 'Profitability',
    meaning:
      'The expected net value per 1,000 exposures: the simulated outcome rate times the value you put on an outcome, less the variant’s cost per thousand.',
    computed: 'Gross is rate times value times 1,000. Net is gross minus cost per mille. The interval follows the rate’s confidence interval.',
    reading: 'A cheaper variant with a slightly lower rate can still earn more. The ranking here can differ from the ranking on the metric.',
  },
  cost: {
    title: 'Cost and time against traditional research',
    meaning:
      'What this experiment cost in model calls at list prices, beside what an online panel or a full-service concept test would charge for the same number of real respondents.',
    reading:
      'The comparison is about money and speed, not evidence quality. Real respondents answer for themselves; synthetic ones stand in for them.',
    method: 'Benchmarks come from published panel pricing; the assumptions are editable and the sources are listed under the tiles.',
  },
  respondents: {
    title: 'Respondents',
    meaning: 'Every person who took part, the order they saw the variants in and what each answered.',
    reading: 'Tick people to filter the whole dashboard to them. Click a name to read their reasons in their own words.',
  },
  frozen: {
    title: 'Frozen at the run',
    meaning:
      'When an experiment runs it keeps its own copy of each respondent as they were that minute. Editing a person or an audience later never changes a finished result.',
  },
  synthetic: {
    title: 'Synthetic respondents',
    meaning:
      'The people who answered are AI customers built from the research, answering in character. Their answers show how such people might react; they are not real customers and they have not been checked against real-world behaviour unless the validation section says so.',
    reading: 'Use the result to decide what deserves a real test, and which questions to ask.',
  },
  sample_experiment: {
    title: 'Sample experiment',
    meaning:
      'A finished experiment from a run on Rhode, the skincare brand, kept with Juno so you can see a result before spending anything. Every filter and every number works exactly as on your own experiments.',
    reading:
      'The thirty respondents and their answers were produced by a scripted stand-in model, not by a live model run. Nothing here is saved to your project, your customers or your reports.',
  },
  objective: {
    title: 'Objective',
    meaning: 'What you want more of. Each objective fixes the questions every respondent is asked and which one is the primary metric.',
    reading: 'Pick the outcome you would actually measure in the market. Everything else becomes a secondary reading.',
  },
  primary_metric: {
    title: 'Primary metric',
    meaning: 'The one number the hypothesis is about. The verdict is judged on it; the other questions are reported alongside.',
  },
  direction: {
    title: 'Direction',
    meaning:
      'Two-sided asks whether the variants differ at all. One-sided asks whether a particular variant does better, which is a stronger claim and needs a reason before the run.',
  },
  values: {
    title: 'What an outcome is worth',
    meaning: 'Money per outcome, such as the value of one click or one purchase. It turns rates into profit per thousand exposures.',
    reading: 'Leave it empty to skip the profitability section.',
  },
  custom_kpi: {
    title: 'Your own KPI',
    meaning: 'An extra question every respondent answers, as yes-or-no or on a scale. It is reported like any other metric and can carry a value.',
  },
  variants: {
    title: 'Variants',
    meaning: 'The things being compared, two to five of them. Give each the copy exactly as a customer would read it. The first variant is the control.',
    reading: 'Change one thing between variants when you can, so a difference has one explanation.',
  },
  images: {
    title: 'Images',
    meaning: 'Attach the creative so respondents react to the picture as well as the words. The description is used when the model backend cannot see pictures, and the report says which happened.',
  },
  repeats: {
    title: 'Repeats per respondent',
    meaning: 'Asking the same person the same question twice and averaging the answers. It smooths out noise but costs more. One is usual.',
  },
  seed: {
    title: 'Seed',
    meaning: 'Fixes the shuffle and the assignment of people to variants, so the run can be reproduced exactly.',
  },
  audience: {
    title: 'Who answers',
    meaning:
      'Build a synthetic sample from the research, pick a saved audience from Customers, or use the active personas. Respondents built here stay out of the square unless you add them to the panel.',
  },
  sample_size: {
    title: 'Respondents',
    meaning: 'How many synthetic people take part, spread across the segments. Thirty is the minimum; fifty or more narrows the intervals.',
    reading: 'More respondents cost more calls. The estimate under the options shows the cost before anything runs.',
  },
  calibration: {
    title: 'Calibration',
    meaning:
      'A check that each respondent stays in character and does not simply agree. Light runs one sycophancy check per person; full runs the eight-call gate. Both cost credits.',
  },
  angle: {
    title: 'Angle',
    meaning: 'A situation or theme to build the people around, such as the gifting season. It shapes who gets built, not what they are asked.',
  },
  reuse: {
    title: 'People already in the project',
    meaning:
      'Build everyone fresh, reuse compatible people first and build the shortfall, or use existing people only, which costs no model calls.',
    reading: 'Compatible means the same brief and the same calibration level.',
  },
  sessions: {
    title: 'Sessions',
    meaning: 'One isolated model call per respondent per variant, times any repeats. Each session starts clean, so nothing said about one variant leaks into the next.',
  },
  report: {
    title: 'The written report',
    meaning: 'The hypotheses, the results, the test in plain words, the profitability table and the limitations, generated from the stored answers and downloadable as a Word document.',
  },
  archetypes: {
    title: 'Archetypes',
    meaning: 'Each archetype is a segment from the research, described by the synthetic people built into it. Every figure on the sheet is a count of those people, computed in code from their profiles.',
    reading: 'Treat the sheet as a portrait of the audience Juno built, not of the market. Open the people behind it to read their words.',
    method: 'Ages, incomes, places, education and occupations are parsed from each profile. Traits, likes, brands and channels are counted as written. Motivations, barriers and triggers are read into fixed behavioural categories by matching the profile text against plain word lists.',
  },
  audience_share: {
    title: 'Share of the audience',
    meaning: 'How much of the synthetic audience this segment makes up: its people divided by everyone Juno has built for this brand.',
    reading: 'It is the composition of what was built, never a market share. When the research expected a different share, that figure is shown beside it.',
  },
  synthetic_people: {
    title: 'Synthetic people',
    meaning: 'Every person here is a simulation built from the research brief: a profile, a backstory and a way of answering. No real person is represented and nothing is a customer record.',
    reading: 'Use them to test ideas and to find the questions to ask real customers, not as a substitute for asking them.',
  },
  calibration_gate: {
    title: 'Calibration',
    meaning: 'A check that a synthetic person stays in character and pushes back on a deliberately bad idea instead of agreeing with everything.',
    reading: 'Passed means the person behaved like a customer under the test. Not run means the check was skipped to save credits, which is the default for experiment respondents.',
    method: 'Light runs one sycophancy probe per person; full runs the eight-call gate used for the interactive panel. Rejected people never enter the square.',
  },
  behaviour_categories: {
    title: 'Behavioural categories',
    meaning: 'What drives people, what holds them back and what makes them buy, read from each profile into a fixed set of categories so the group can be compared at a glance.',
    computed: 'Each profile is matched against plain word lists, one per category. A person can fall into several categories, and one whose words match none is left out rather than guessed.',
    reading: 'The chip shows how many people fall into the category and the share of the group. Open the people to read the sentence behind the count.',
    method: 'Categories for motivation: results and quality, belonging and sharing, identity and taste, confidence and self-care, value and control, being first, ease and routine. Barriers: price and value doubts, hype and trust, skin fit, availability, too much choice, habit, time. Triggers: reviews and proof, friends and creators, launches, deals and bundles, running out, gifts and occasions, seeing it in person.',
  },
  price_sensitivity: {
    title: 'Price sensitivity',
    meaning: 'A reading of how much money matters to each person, taken from what their profile says about buying, deciding and what holds them back.',
    computed: 'Words such as deal, budget, waits for a sale or overpriced count towards hunting deals; words such as splurge, premium or buys fast count towards paying for premium. The balance decides the stop; a tie or no words is in between.',
    reading: 'It is a reading of words, not a measured score. Small groups move a lot with one person, so the count is shown with the share.',
  },
  panel: {
    title: 'The interactive panel',
    meaning: 'The people who appear in the square and can be interviewed, called and seated at a round table.',
    reading: 'Respondents built for experiments stay out until you add them. Finished experiments keep their frozen copy either way, so promoting or removing someone changes nothing already run.',
  },
  audiences: {
    title: 'Audiences',
    meaning: 'The sets of people experiments draw from. Built samples come from the generator; saved sets are picked by hand. Both stay editable and can be reused across experiments.',
    reading: 'Editing an audience never changes a finished run, because every run keeps its own frozen copy of who took part.',
  },
  frozen_copy: {
    title: 'Frozen at the run',
    meaning: 'When an experiment ran, it stored a copy of each respondent as they were at that minute: profile version, calibration record and segment.',
    reading: 'Edits to this audience, reworks or panel moves made later do not touch those results, and a person\'s earlier answers are never fed into a later prompt.',
  },
};
