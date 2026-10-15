---
name: appraise-evidence
description: After the full-text PDFs are in and before summarising - re-scores each paper's relevance from its full text (keeping the abstract score and the reason for any change), drafts the claims the evidence bears on for the user to adjust, links each paper to its claims (supports / contradicts / mixed), rates what each paper uniquely adds and how strong its evidence is relative to the other papers on the same claim, and rates each claim's combined evidence including triangulation across methods. Use when the user says "appraise the papers", "re-rank on the full text", "which claims does the evidence support", "group the papers by claim", "how strong is the evidence", or after retrieve-pdfs finishes.
---

# Appraise the evidence (full text, claims, strength)

Sits between retrieve-pdfs and summarise-articles. Inputs:

- `lit-review/protocol.md` (question, rubric)
- `lit-review/shortlist.csv`
- `lit-review/pdfs/pdf_status.csv`

Outputs:

- `fulltext_score` / `fulltext_reason` / `fulltext_change` in `corpus.csv` (and a refreshed shortlist)
- `lit-review/claims.json`, `lit-review/claim_links.csv` and `lit-review/claims_table.md`
- a "Claims" section in the protocol

Offline and keyless - Claude runs every step itself (scripts in `lit-review/scripts/`; if missing or outdated, copy them as described in the setup-keys skill, "Scripts in the project"). Follow the manage-volume decision rules, and report each step in the standard format (manage-volume `references/status-report.md`).

## 1. Text

`python3 lit-review/scripts/pdf_to_text.py --status lit-review/pdfs/pdf_status.csv --out lit-review/text --strip-references`

Add `--root linked=<mounted path>` (or `storage=`, `folder1=`) when the library folder is mounted in this session at a different place from the user's computer (setup-library step 6). If it reports PDFs as not reachable, request access to that folder and re-run - do not appraise those papers from the abstract without saying so. For files flagged as scans, read the PDF pages as images.

## 2. Full-text relevance

The first score came from the title and abstract; the full text often changes the picture (the population turns out to be different, the device was never tested on people, the abstract overstated the result).

1. `python3 lit-review/scripts/rank_helper.py export lit-review/corpus.csv --stage fulltext --only lit-review/shortlist.csv --batch-size 5 --out lit-review/rank_batches` - each entry shows the abstract score and reason and where the text file is.
2. Read each paper's text (methods and results first) and score it against the same rubric: 3 core, 2 supporting, 1 tangential/exclude. Write `scores_fulltext_<nnn>.jsonl`:
   `{"id": "r1a2b3c4", "score": 2, "reason": "full text: healthy volunteers only, pain not measured - abstract implied patients"}`
   Whenever the score differs from the abstract score, the reason must say what in the full text changed it.
3. `python3 lit-review/scripts/rank_helper.py apply lit-review/corpus.csv lit-review/rank_batches/scores_fulltext_<nnn>.jsonl --stage fulltext` (records `fulltext_change`: +1, -1, =).
4. `rank_helper.py stats lit-review/corpus.csv` shows the distribution and the changes. Report the papers that moved, with the reason.
5. Refresh the shortlist so later steps see the new columns, with the same options as when it was made (protocol log): `rank_helper.py top lit-review/corpus.csv --min-score 3 --only lit-review/shortlist.csv --sort-by fulltext_score --out lit-review/shortlist.csv` (`--only` keeps exactly the current shortlist, so papers cut earlier by a priority pass or `--max-n` do not come back).

The full-text score decides what happens next:
- 3: full summary.
- 2: full or short summary, by volume (manage-volume option G).
- 1: no summary. List these with the reason, and recommend the user confirms dropping them.

The abstract score stays, for the record.

Parallel helpers (as in rank-relevance): only when the user has agreed for this project. One to three papers per helper, full text in the prompt unless it can read the project, the rubric and anchors verbatim, JSONL output only. Check two helper scores against the text yourself.

## 3. Claims

Draft 3-8 claims from the research question and what the papers actually test. A claim is one testable statement at the level the question needs, e.g. "Vibration applied near the painful site reduces acute pain in adults" - not a topic ("vibration"). Include claims that the papers contradict, not only those they support.

Show them as one block with the number of papers that bear on each (from your reading in step 2), and ask the user to adjust, merge or add ("change anything - otherwise I'll use these"). Write `lit-review/claims.json`:

```json
[{"id": "C1", "claim": "Vibration near the painful site reduces acute pain in adults"},
 {"id": "C2", "claim": "..."}]
```

Copy the agreed claims into the protocol under "Claims" (formulate-queries `references/protocol-template.md`). Never change a claim's wording silently later; add a new id instead and note it in the protocol.

## 4. Link papers to claims, with contribution and strength

For each paper with full-text score 2-3, and each claim it bears on, write one JSONL line (`lit-review/rank_batches/claim_links_<nnn>.jsonl`; format in `claims.py` docstring):

- **direction** - supports / contradicts / mixed / context (bears on the claim without testing it).
- **method** - a short method family (RCT, lab psychophysics, field trial, physiological measure, qualitative, review ...). Use the same labels across papers so the method count is meaningful.
- **strength** (3/2/1) - relative to the other papers on the SAME claim: design, sample size, control or comparator, blinding, measures, risk of bias, and whether the result actually answers the claim. The note names the deciding factor ("largest sham-controlled trial on C1").
- **contribution** (3/2/1) - what this paper adds that the others on the claim do not: a new population, method, outcome, setting or mechanism (3 = unique, 2 = some new, 1 = repeats stronger work). The note says what is new, or which paper it duplicates.

Rate strength and contribution only after all papers on a claim have been read, so the comparison is real. Then `python3 lit-review/scripts/claims.py apply lit-review/rank_batches/claim_links_<nnn>.jsonl` and `claims.py unlinked lit-review/shortlist.csv` (papers not yet linked).

## 5. Combined strength per claim

For each claim, judge the combined evidence:
- **strong** - consistent results from several strong papers, ideally with different methods.
- **moderate** - consistent, but fewer or weaker papers, or one method only.
- **limited** - few or weak papers.
- **conflicting** - strong papers disagree.
- **insufficient** - too little to judge.

Triangulation counts. Papers using different methods (e.g. a lab study plus a field trial plus a physiological measure) that agree support a claim more strongly together than any one alone, because their weaknesses differ. Say so in the note when it applies. Say it too when agreement comes only from one method family, or from one research group.

Write `claim_ratings.jsonl` (`{"claim": "C1", "combined_strength": "moderate", "note": "..."}`), then run `claims.py rate lit-review/rank_batches/claim_ratings.jsonl` and `claims.py table --out lit-review/claims_table.md`.

Report in the standard format. Lead with the claims and their combined strength. Name the papers that carry each claim and the ones with low contribution, which could get short summaries. Give the decision needed on the full-text score 1 papers. Then hand over to summarise-articles.
