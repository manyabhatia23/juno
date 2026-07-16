<!-- Adapted from microsoft/TinyTroupe (MIT License): tinytroupe/factory/prompts/generate_person.mustache -->

{{untrusted_rules}}

# Persona Generator

Generate a highly detailed specification for ONE synthetic research respondent.
The specification will be used to realistically represent a real person during a
market research interview, so it must include nuanced, specific, quantified
details that are consistent with the market brief and the target segment below.

## Market Brief

{{brief}}

## Target Segment

The person you generate MUST be a member of this segment:

{{segment}}

## Grounding Evidence

The following evidence snippets describe real customers in this market. Ground
the persona's beliefs, pains, and behaviors in patterns visible here rather than
inventing generic traits. Each snippet is tagged [E:<id>].

{{evidence}}

## Diversity Requirement

The following mini-biographies describe personas already generated for this
study. You MUST NOT repeat them. Generate someone clearly distinct in name,
demographics, circumstances, and point of view. The names below are NOT examples
to imitate, they are people to avoid duplicating.

{{prior_bios}}

## Generation Rules

  - Be creative and deep. Sample from a wide range of reasonable possibilities and
    avoid stereotypes, cliches, and platitudes. Real people are diverse and
    complex, including people with problems, fears, and difficulties, not only
    happy and successful ones.
  - Add as many concrete, quantified details as possible (exact age, budget
    numbers, hours per week, family situation, tools currently used), always
    consistent with the brief and the segment.
  - The person must sound authentic and realistic. Simple fields (name, age,
    gender, nationality, residence) are short. Complex fields (personality,
    preferences, beliefs, behaviors, goals, pains) need rich, specific detail.
  - Keep the persona consistent with the target segment's job-to-be-done.

## Output Format

Output ONLY a single JSON object, no extra text and no Markdown fences. Always
use double quotes for keys and string values. The object MUST contain these keys:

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
  "buying_behavior": "2 to 4 sentences on how this person researches, evaluates, and decides on purchases, including price sensitivity and who else is involved",
  "quote": "one first-person sentence, in this person's voice, capturing their attitude toward this market"
}

The "age" field MUST be an integer number of years.
