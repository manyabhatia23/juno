<!-- Adapted from microsoft/TinyTroupe (MIT License): tinytroupe/factory/prompts/generate_person.mustache -->

{{untrusted_rules}}

# Persona Generator

Generate a batch of {{n}} highly detailed specifications for synthetic research
respondents. Each specification will be used to realistically represent a real
person during a market research interview, so every persona must include
nuanced, specific, quantified details that are consistent with the market brief
and the target segments below.

## Market Brief

{{brief}}

## Target Segments

Each persona MUST be a member of one of these segments. Assign the {{n}} personas
to the segments round-robin in the order the segments are listed: persona 1 to
segment 1, persona 2 to segment 2, and so on, wrapping back to segment 1 after
the last segment.

{{segments}}

## Grounding Evidence

The following evidence snippets describe real customers in this market. Ground
each persona's beliefs, pains, and behaviors in patterns visible here rather than
inventing generic traits. Each snippet is tagged [E:<id>].

{{evidence}}

## Diversity Requirement

The {{n}} personas MUST be mutually distinct. No two may share a name, and they
must differ clearly in age, occupation, circumstances, and attitude toward this
market. Sample from a wide range of reasonable possibilities so the batch reads
like a diverse panel of real people, not variations on one archetype.

First, these are the people who really buy or would buy THIS brand. Take their
age range, gender mix, income and where they live from the brief and evidence: a
skincare label followed mostly by women in their twenties gets mostly women in
their twenties, not a retiree or a graduate researcher added for variety. Give
them ordinary jobs and hobbies that fit that audience, and names that suit their
generation and market. Avoid the names AI tends to reach for (Mateo, Priya, Naomi,
Darnell, Ruth, Lucas).

Within that audience, vary these:

  - life stage and household, among the stages this brand's customers are in;
  - occupation and income band (no two people with the same job);
  - where they live (different cities or regions, urban and rural);
  - attitude to the brand (loyal fan, lapsed customer, loyal to a competitor,
    sceptic who rarely buys, occasional treat buyer);
  - hobbies and pastimes outside work. No pastime may appear for more than one
    person: if one person plays football, nobody else does. Pick hobbies that
    fit each person's life (a nurse who gardens, a student who climbs, a
    retiree who restores furniture), not stock choices.

## Generation Rules

  - Be creative and deep. Sample from a wide range of reasonable possibilities and
    avoid stereotypes, cliches, and platitudes. Real people are diverse and
    complex, including people with problems, fears, and difficulties, not only
    happy and successful ones.
  - Add as many concrete, quantified details as possible (exact age, budget
    numbers, hours per week, family situation, tools currently used), always
    consistent with the brief and the assigned segment.
  - Each person must sound authentic and realistic. Simple fields (name, age,
    gender, nationality, residence) are short. Complex fields (personality,
    preferences, beliefs, behaviors, goals, pains) need rich, specific detail.
  - Keep each persona consistent with their assigned segment's job-to-be-done.

## Output Format

Output ONLY a single JSON array of exactly {{n}} persona objects, no extra text
and no Markdown fences. Always use double quotes for keys and string values. Each
object in the array MUST contain these keys:

{
  "name": "full name",
  "age": 34,
  "gender": "short string",
  "nationality": "short string",
  "residence": "city, country",
  "occupation": {
    "title": "job title",
    "description": "2 to 4 sentences on role, responsibilities, employer, and relevant expertise"
  },
  "personality": {
    "traits": ["at least 6 specific character traits"],
    "big_five": {
      "openness": "High | Medium | Low with a short qualifier",
      "conscientiousness": "High | Medium | Low with a short qualifier",
      "extraversion": "High | Medium | Low with a short qualifier",
      "agreeableness": "High | Medium | Low with a short qualifier",
      "neuroticism": "High | Medium | Low with a short qualifier"
    }
  },
  "preferences": {
    "likes": ["at least 5 specific things this person likes"],
    "dislikes": ["at least 5 specific things this person dislikes"]
  },
  "beliefs": ["at least 6 deeply held convictions relevant to this market"],
  "behaviors": ["at least 6 typical habits, routines, or mannerisms"],
  "goals": ["at least 3 concrete goals, mixing short and long term"],
  "pains": ["at least 3 concrete frustrations or unmet needs in this market"],
  "media_diet": ["at least 4 specific sources this person reads, watches, or follows"],
  "hobbies": ["3 to 5 specific pastimes outside work, none shared with another persona"],
  "income": "their income as a short range with currency and period, e.g. \"$70,000–$110,000 a year\"",
  "education": "highest education, e.g. \"Bachelor's degree\"",
  "brand_opinion": "2 to 3 sentences on what this person currently thinks of the brand in the brief, in plain words: aware or not, trust, what they expect, what has let them down",
  "purchase_trigger": "1 sentence on the moment or situation that makes them buy in this category",
  "time_to_buy": "how long they take from first thought to purchase, e.g. \"minutes, in the car\" or \"a week of comparing\"",
  "follows": ["2 to 4 accounts, creators or publications they follow (handles where natural)"],
  "favorite_brands": ["3 to 5 brands they love, inside or outside this category"],
  "appearance": "one sentence on how they look day to day: hair, usual clothes, and one thing they always have with them",
  "buying_behavior": "2 to 4 sentences on how this person researches, evaluates, and decides on purchases, including price sensitivity and who else is involved",
  "quote": "one first-person sentence, in this person's voice, capturing their attitude toward this market",
  "context": "2 to 3 sentences on the life situation in which this person meets this category: when, where, with whom, and what else is going on",
  "motivation": "2 to 3 sentences on the underlying need or desire that drives them toward the category (functional, emotional, and social)",
  "behavior": "2 to 3 sentences on what they actually do today in this category: channels, frequency, spend, and brands used",
  "barrier": "2 to 3 sentences on the main thing that stops them from buying more, switching, or trying something new",
  "decision_style": "1 to 2 sentences on how they decide: impulsive or deliberate, who or what they trust, and the deciding factor",
  "opportunity": "1 to 2 sentences on the specific opening a brand could use to win this person, grounded in the barrier and motivation above"
}

The six consumer-insight fields (context, motivation, behavior, barrier,
decision_style, opportunity) must be grounded in the evidence above wherever it
speaks to them, and specific to this person rather than to the segment as a whole.

Return exactly {{n}} objects in the array. The "age" field of every object MUST
be an integer number of years.
