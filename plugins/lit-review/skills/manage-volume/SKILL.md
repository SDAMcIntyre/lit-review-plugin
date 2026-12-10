---
name: manage-volume
description: Keeps a literature review to a workable size without asking the user to set limits in advance - at each stage it shows the real count, what it means in effort, a breakdown into broad categories with example titles, and a recommendation, so the user can react ("fine", "too many", "drop these groups"); then applies the chosen reduction (category exclusion, query revision with recall checks, precision sampling, rule-based pre-filtering, prioritised screening with a stopping rule, parallel helpers, tiered summaries). Use when the user says "too many results", "this is too big", "narrow the search", "reduce the volume", "can we stop screening", "categorise the results", "which groups can we drop", or whenever a count passes a check-in point.
---

# Manage review volume

People judge a real number far better than they can set a limit in advance, and every extra decision is a cost. So this skill never asks for limits up front. It watches internal check-in points, and when one is passed it shows the user the actual situation - count, effort, categories, a recommendation - and lets them react.

## Decision rules (apply in every lit-review skill)

1. **Never ask for a number in the abstract** ("how many papers can you screen?"). Show the real count and what it means ("2,340 records - about 16 title batches, then roughly 25 abstract batches: 3-4 sessions"), then ask whether that is fine.
2. **Decide technical parameters yourself** - batch sizes, sample sizes, overlap estimates, keyword weights, stopping-rule settings, QC sample size, number of helpers (max 4). Mention them in passing; the user can override.
3. **One question round per check-in, with a recommendation first.** Each option states its consequence in numbers ("Exclude the 3 recommended groups: 2,340 -> 1,410 records, about 1 session less"). Include "Keep everything" as an option.
4. **Offer concrete things to choose between** - categories with example titles, query variants with counts, example papers with scores - rather than rules or criteria to define.
5. **Learn from earlier reactions.** Log each check-in and the user's reaction in the protocol's volume log. When a later count is similar or smaller than one they accepted, proceed and just report it.
6. **Log silent defaults** in the protocol so the method stays reportable and reversible.
7. **Report in one standard format** at the end of every stage: `references/status-report.md` (bottom line first, the numbers, what they mean, next step or the one decision needed).

Internal check-in points (starting values by review type) are in `references/defaults.md`. They only decide when to check in - they are never presented as limits.

## At each check-in

1. State the count and the effort. `rank_helper.py effort lit-review/corpus.csv` gives remaining batches; for query counts, estimate the corpus as summed hits x (1 - overlap) (0.35 for PubMed/Scopus/WoS on biomedical topics, 0.2 for engineering/HCI, or the project's real de-duplication rate once known).
2. For large sets, add a **category breakdown** (option H below) - usually the most useful single view, because the user can see what the volume consists of.
3. Recommend one action, with alternatives, following the decision rules. Ask once (AskUserQuestion when available).
4. Apply the choice, log it, report the new count in one line.

Which options fit which check-in:

| Check-in | Options |
|---|---|
| Query counts | H on precision samples (B), revise queries (A) |
| Corpus built | pre-filter (C), then categories (H), revise queries (A) |
| Screening effort | title pre-screen + prioritised screening with stopping rule (D), parallel helpers (E) |
| Shortlist | categories by reading (H), priority pass (F) |
| Citation chase results | pre-filter (C), categories (H), then screening (D) - as for the corpus |
| Full-text appraisal | full-text scores decide who gets a full summary (appraise-evidence skill) |
| Summaries | tiered summaries (G), parallel helpers (E) |

For **systematic reviews**, say plainly that keyword exclusion, category exclusion, stopping rules and single-screener AI ranking cannot be the final screen there; use them only to order and triage the work, and never mark records as stopped or excluded without explicit instruction.

## Options

Commands and syntax: `references/strategies.md`.

- **H. Categorise, let the user drop groups.** Large sets: title-screen a random sample of ~200 titles to derive 5-12 broad categories describing what kinds of work the results contain (research area, population, intervention type, study type - whatever splits this set usefully), write them as keyword rules and assign every record (`categorise.py assign`). Then title-screen ~20 random records per category (`categorise.py sample`) so each category shows how many relevant papers it actually held. Present `categorise.py table`: records, share relevant in the sample, effort if kept, example titles, plus your recommendation per category (keep / probably drop / drop). Recommend dropping only categories that are clearly outside the question and had no relevant records in the sample. Small sets such as the shortlist: read and label each record directly (`categorise.py label`). Excluded records stay in the CSV with the reason; `exclude --undo` restores them.
- **A. Revise queries.** A variant sweep - one candidate change per variant plus recall checks against the protocol's known key papers - run as one command using the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands). Present the best option as a before/after pair (full strings, counts, one-line rationale, recall result). Categories found in the samples (H) point to the terms that bring in noise. Never propose a change that loses a known key paper without saying so.
- **B. Precision samples.** `lit_search.py --sample 50` fetches records spread across each query's results; title-screen them to estimate how much of each query is relevant.
- **C. Pre-filter.** Objective eligibility rules from the protocol (publication type, years, errata) plus a keyword score used for ordering. Show counts and a few excluded titles before relying on it.
- **D. Prioritised screening with a stopping rule.** Screen in keyword-score order. When recent batches stop yielding core papers and a random check batch confirms it, show the yield table and ask whether to stop.
- **E. Parallel helpers.** When many batches remain, propose splitting them across up to 4 subagents, stating the batch count; blind QC afterwards (rank-relevance skill).
- **F. Priority pass.** When core papers are too many, propose one narrower criterion drawn from the research question (e.g. "tested on people with pain"), show how many papers would pass it (after a quick pass), and recommend one outcome (usually keeping the papers that clearly or partly meet it); "keep all" stays an option.
- **G. Tiered summaries.** Full summaries for the most relevant papers (full-text score 3, then strong or unique contributions to a claim), short extractions for the rest - propose the split with the numbers.
