Front matter keys become columns in evidence_table.csv. Keep values on one line. Add or
rename extraction keys to match the protocol's "Summary focus", but use the same keys for
every article in a project.

```markdown
---
id: r1a2b3c4
citation: Smith A, Berg L (2023). Journal of Pain 24(3):100-112. doi:10.1016/...
relevance: 3
fulltext_score: 3
addresses_rq: directly | partly | background
claims: C1 supports (strength 3, contribution 2); C3 mixed (strength 1, contribution 3)
study_type: randomised controlled trial | cohort | cross-sectional | lab study | review | design paper | ...
population: 60 adults with chronic low back pain (mean age 52)
intervention: vibrotactile belt, 100 Hz, 20 min/day, 4 weeks
comparator: sham belt (identical, no vibration)
outcomes: pain intensity (visual analogue scale, VAS), function (Oswestry Disability Index, ODI)
key_finding: pain -1.8 points on a 10-point scale (95% CI -2.6 to -1.0) vs sham at 4 weeks
evidence_strength: moderate - single sham-controlled trial, 60 people, 4 weeks
source: full text | abstract only
depth: full | short
---

# Smith et al. 2023 - Vibrotactile belt for chronic low back pain

**Bottom line.** One or two sentences: what this paper tells us about <the question>, how
strong that evidence is, and why it matters. For example: "A 4-week sham-controlled trial
found a small but clinically meaningful pain reduction from a vibrating belt in 60 adults
with chronic low back pain - moderate evidence for C1, the first in a home setting."

**What the data show.** Start with the main result, with numbers (effect sizes,
confidence intervals (CIs), p-values, follow-up), then how it was obtained: design,
setting, sample, intervention, comparator, measures. Give each named method, measure or
device part's purpose in the same sentence, or in one extra sentence at most: "compared
with a sham belt - identical but not vibrating - to control for placebo effects". Methods in
lit-review/glossary.md get the short in-sentence version only.

**What the authors conclude.** Their interpretation and claims, reported as theirs ("The
authors conclude that ..."). Mark any claim that goes beyond the data:
[beyond the data: tested for 4 weeks, claimed for long-term use] or [speculative: mechanism
not measured].

**Assessment.** Claude's own judgement, kept apart from the paper's: the strength of the
evidence for the question and each linked claim, how it compares with the other papers on
those claims, what it adds, and the limitations that matter (small n, no control, healthy
volunteers, short duration, industry funding).

**Details.** Anything else needed for the summary focus (dose, device specification,
adverse events, analysis choices), most important first.

**Key passages.** (p. 5) "short quote if essential"; Results §3.2 for effect sizes.
```

Short extraction (`depth: short`): the same front matter, the **Bottom line**, and one
**Assessment** sentence.

## glossary.md (one per project)

`lit-review/glossary.md` explains the methods, measures and terms that come up in several
papers, so each summary can stay short. The compiled summaries file (`ALL.md`) opens with it.
Keep each entry brief: what it is and what it is for, in one to three sentences.

```markdown
# Glossary

## Methods
- **Sham control** - an identical-looking device or procedure that does nothing active;
  comparing against it separates the device's real effect from placebo effects.

## Measures
- **Visual analogue scale (VAS)** - a 10 cm line from "no pain" to "worst pain imaginable"
  on which people mark their pain; a change of about 1-2 cm is usually considered noticeable.

## Terms
- **Nociception** - the nervous system's detection of harmful stimuli; not the same as the
  experience of pain.
```
