# Search protocol - <short project title>

_Last updated: <date>_

## Research question
<one sentence>

Review type: <scoping / systematic / narrative / rapid>

## Concepts
| Concept | Controlled vocabulary | Free-text terms |
|---|---|---|
| A: <name> | <MeSH ...> | <term; term*; "phrase"> |
| B: <name> | | |

## Eligibility
Include: <populations, study designs, languages, years, peer-reviewed full papers ...>
Exclude: <case reports, conference abstracts without full paper, non-English ...>

## Databases
| Database | Access | Query ids |
|---|---|---|
| PubMed | API | A-P1 ... |
| ACM DL | manual export → lit-review/manual/ | string below |

Manual strings:
- ACM: <string>

## Known key papers (recall check)
- <citation / DOI>

## Volume log
Each check-in: what the user was shown and how they reacted. Later similar decisions follow these reactions.

| Date | Stage | Count shown | Effort shown | Recommendation | User's decision | Result |
|---|---|---|---|---|---|---|
| | | | | | | |

## Defaults applied
Technical choices Claude made without asking (the user can change any of them):
- <e.g. batch sizes 150 titles / 40 abstracts; overlap estimate 0.35; stopping rule 3 empty batches + random check>

## Ranking rubric
_Drafted by Claude from the question; refined during calibration on real examples._
- **3 - Core**: <directly answers the question, e.g. evaluates X for Y in humans>
- **2 - Supporting**: <relevant mechanism, adjacent population, design insight>
- **1 - Tangential / exclude**: <off-topic, wrong study type, fails eligibility>
Topics (optional): <A = ..., B = ...>

## Claims
_Drafted from the question and the full texts in the appraise-evidence step; adjusted by the user. Mirrors lit-review/claims.json. Never reword a claim in place - add a new id._
| Id | Claim | Combined evidence |
|---|---|---|
| C1 | <one testable statement> | <strong / moderate / limited / conflicting / insufficient> |

## Summary focus
<what each article summary must extract, e.g. device type, actuation, dose, pain outcome, effect size>

## Search log notes
- <date>: <what was run / changed and why>
