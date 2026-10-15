---
name: rank-relevance
description: Screens and ranks literature search results for relevance to the research question directly in the conversation (no LLM API or API billing) - rule-based pre-filter, optional category breakdown, title pre-screen, abstract scoring against the protocol rubric in keyword-priority order with a stopping rule, optional parallel subagents with blind quality checks - writing scores and reasons into corpus.csv and producing a shortlist. Use when the user says "rank the results", "screen the abstracts", "prioritise the papers", "score relevance", "title screening", "which papers are most relevant", or "make a shortlist".
---

# Rank relevance of search results

Claude does the screening itself (or through subagents), batch by batch, and stores decisions with `rank_helper.py`, `prefilter.py` and `categorise.py` (project copy in `lit-review/scripts/`; if missing or outdated, copy it as described in the setup-keys skill, "Scripts in the project"). These steps are offline and need no keys, so Claude runs them itself. Everything is resumable - only unscored records are exported.

Follow the decision rules of the manage-volume skill throughout: show real counts and effort, recommend, ask once per check-in, and set technical parameters yourself.

## 0. Prepare

- Read `lit-review/protocol.md`: research question, eligibility, rubric, topics, volume log and defaults applied. No rubric: draft one from the question yourself (3 core / 2 supporting / 1 tangential-or-exclude, concrete criteria) - the user judges it on real examples in step 2, not in the abstract.
- `python3 lit-review/scripts/rank_helper.py stats lit-review/corpus.csv` and `rank_helper.py effort lit-review/corpus.csv`.

## 1. Plan the funnel

Choose the route from the size and review type (thresholds: manage-volume `references/defaults.md`), then tell the user in two or three lines what you will do, with counts and approximate batches/sessions. Only ask if a check-in point is passed.

1. **Pre-filter** (when > ~300 records): write `lit-review/screening_rules.json` from the protocol and run `prefilter.py` (manage-volume `references/strategies.md`, C). Report the rule counts with 3-5 example excluded titles. This also computes `kw_score`, which orders all later exports so the most promising records come first.
2. **Category breakdown** when the remaining effort passes the check-in point: manage-volume option H. The user drops whole groups they can see are off-topic - usually the biggest single reduction for the least effort on their side.
3. **Title pre-screen** when many records remain: `--stage title`, keep / maybe / drop, ~150 titles per batch. When unsure, "maybe".
4. **Full screening** (title + abstract). Records dropped at title stage are never exported. Add `--only-title-keep` once the title stage has covered everything, so only keep + maybe records are exported (the export warns if some still lack a title decision).
5. **Stopping rule** (not for systematic reviews): check `yield` after every batch.
6. **Shortlist**, with a category view and, if needed, a priority pass.

Never pretend to have screened records that were not read.

## 2. Calibrate on real examples (first time per project)

Score one batch, then show the user about 10 examples across the scores (title, your score, one-line reason) and ask a single question: which, if any, they would score differently. Turn their corrections into rubric clarifications (e.g. "must address BOTH touch AND pain for a 3") and record them. Keep 2-3 agreed examples as anchors in the protocol and re-read them before each later batch to avoid drift.

## 3. Screening loop

1. Export: `python3 lit-review/scripts/rank_helper.py export lit-review/corpus.csv --stage full --batch-size 40 --out lit-review/rank_batches` (add `--only-title-keep` after a complete title stage; title stage: `--stage title --batch-size 150`). It reports the reading volume. Export replaces unscored batch files with the same prefix, so finish (or apply) outstanding batches first.
2. Read one batch file and decide each record against the rubric, using only what the title/abstract supports. Missing abstract: judge on title and say "title only" in the reason.
3. Write `lit-review/rank_batches/scores_<stage>_<nnn>.jsonl`, one line per record:
   - full: `{"id": "r1a2b3c4", "score": 3, "reason": "RCT of vibrotactile belt for chronic LBP; pain outcome", "topic": "A"}`
   - add `"format": "abstract-only"` when the record is a conference or meeting abstract rather than a paper - typical signs: a journal supplement ("Suppl", page numbers like S95), "Meeting Abstract" / "Conference Abstract" in the type, no DOI (the export shows "no DOI"), a very short abstract. Say so in the reason too. The PDF step then does not chase a full paper that does not exist. To mark records after screening: `rank_helper.py mark lit-review/corpus.csv --ids <id>,<id> --format abstract-only --also lit-review/shortlist.csv`.
   - title: `{"id": "r1a2b3c4", "decision": "keep", "reason": "wearable + pain"}`
   Reasons: one short, specific clause naming what makes it fit or fail - not a restatement of the title. Base it on what the study did (design, population, measure), not on the authors' framing of their result.
4. Apply: `python3 lit-review/scripts/rank_helper.py apply lit-review/corpus.csv <file> --stage <stage>` - always pass the matching `--stage` (title decisions with `--stage title`); invalid values are rejected. Fix any skipped lines.
5. Stopping rule: `python3 lit-review/scripts/rank_helper.py yield lit-review/corpus.csv --last 3 --min-records 100`. On "STOPPING RULE MET", screen one random check batch (`export --stage full --order random --limit 40 --prefix check`); if it has no core paper either, show the yield table ("the last 140 records held no core paper; 1,030 remain, mostly low keyword scores") and recommend stopping. On yes: `rank_helper.py stop lit-review/corpus.csv --reason "<rule, batch, date>"` and log it. The stopped records stay in the corpus.
6. One-line progress update every few batches (screened / remaining / core so far).

Score by relevance to the question, not study quality - quality appraisal is a separate step.

## 4. Parallel helpers

When more than about 10 batches remain, propose splitting them across up to 4 subagents, with the batch count ("38 abstract batches left - split across 4 helpers?"). Ask once per project; a yes covers later screening in that project (log it).

- One general-purpose subagent per batch file. Put in each prompt: the research question, the rubric verbatim, the 2-3 anchor examples with their scores, the output format (JSONL lines only, exact keys as above, nothing else), and the batch text itself (paste it in, unless the subagent can read the project folder).
- Write each returned JSONL to `scores_<stage>_<nnn>.jsonl` and apply with `--by subagent`. Re-run a batch whose output has missing ids or invalid lines.
- **Blind QC** after the helpers finish (and every ~10 batches in long runs): `rank_helper.py qc-export lit-review/corpus.csv --n 40`, re-screen that file yourself (or with a fresh subagent if you did the originals) without looking at earlier scores, save as `scores_qc.jsonl`, then `rank_helper.py qc-compare lit-review/corpus.csv lit-review/rank_batches/scores_qc.jsonl`. Kappa below 0.6: show the user a few disagreements as examples (same format as calibration), refine the rubric, re-screen the affected batches.
- Do not use the Workflow tool unless the user explicitly asks for a workflow.

## 5. Shortlist and report

1. `python3 lit-review/scripts/rank_helper.py top lit-review/corpus.csv --min-score 3 --out lit-review/shortlist.csv` (add `--min-score 2` if the question is broad and core papers are few).
2. Report the count with what it means downstream ("54 core papers: about 54 PDFs to find and 54 summaries").
3. If it passes the shortlist check-in point, label the shortlist into categories by reading (manage-volume H, small-set mode), show `categorise.py table lit-review/corpus.csv --only lit-review/shortlist.csv` with examples and your recommendation, and let the user drop groups. If that is not enough, propose the priority pass (manage-volume F). Refresh with `top` after exclusions; use `--max-n` only to apply a count the user has chosen from real options.
4. `rank_helper.py by-source lit-review/corpus.csv` shows relevance per query/database - mention queries with few or no unique relevant records.
5. Report in the standard format (manage-volume `references/status-report.md`): score distribution (by topic or category), what was pre-filtered, excluded by category or stopped and why, the top items (title, year, reason), and borderline patterns. The user makes final inclusion decisions. Next: offer citation chasing from the shortlist once (chase-citations skill; recommend it for systematic reviews), then retrieve-pdfs, then appraise-evidence re-scores the shortlist on the full text.
