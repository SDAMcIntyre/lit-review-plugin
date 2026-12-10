# Volume strategies - how to

All paths are relative to the project root; scripts are in `lit-review/scripts/`.
Commands marked **(network)** use keys or the internet. Follow the [command execution check](../../run-search/SKILL.md#choose-how-to-run-commands). The other commands run offline.

## H. Categories

Large set (corpus, or precision samples):
1. `python3 lit-review/scripts/rank_helper.py export lit-review/corpus.csv --stage title --order random --limit 200 --batch-size 200 --out lit-review/rank_batches/catsample` - read the titles (do not score yet).
2. Derive 5-12 broad, mutually distinct categories that describe what the results contain. Good splits are the ones the user can judge at a glance: research field (e.g. "Dentistry / oral pain", "Robotic rehabilitation"), population ("Animal studies"), intervention family ("Drug trials", "Acupuncture"), study type ("Reviews"). Put specific categories before broad ones. Name them in plain words.
3. Write `lit-review/categories.json` (format in `categorise.py` docstring) and run `python3 lit-review/scripts/categorise.py assign lit-review/corpus.csv --rules lit-review/categories.json`. If more than a quarter is "Uncategorised", look at those titles and add or widen categories.
4. `python3 lit-review/scripts/categorise.py sample lit-review/corpus.csv --per 20` -> title-screen `category_sample_title_batch.txt` against the rubric and apply it with `rank_helper.py apply --stage title` (this is real screening work, not a throwaway).
5. `python3 lit-review/scripts/categorise.py table lit-review/corpus.csv --examples 3` and present it: for each category the records, share, "kept" in the sample, effort if kept, and 2-3 example titles, plus your recommendation (keep / probably drop / drop) with a few words of why.
6. Ask once. AskUserQuestion allows at most 4 options per question, so offer e.g. "Drop the recommended groups (names) - N -> M records (Recommended)", "Drop only the clear ones (names)", "Keep everything"; the user can type other names in the free-text box.
7. `python3 lit-review/scripts/categorise.py exclude lit-review/corpus.csv --categories "<name>" ... --note "user <date>"`, log it, report the new count and effort. `--undo` restores (to the pre-filter result as of the latest `prefilter.py` run).

Small set (shortlist, up to a few hundred records): read each record and assign one category (and any secondary ones) yourself: JSONL `{"id": "...", "category": "Vibration devices", "also": ["Reviews"]}` -> `categorise.py label`. Then `categorise.py table lit-review/corpus.csv --only lit-review/shortlist.csv`. After exclusions, re-run `rank_helper.py top` to refresh the shortlist.

Categories also help later: they make natural sections for the synthesis, and a category the user drops often points to a NOT term or narrower synonym for future searches (option A).

## A. Query variant sweep

1. Copy the queries to revise into `lit-review/query_variants.json`, one object per candidate change. Keep the original, and give variants ids `<id>~<tag>` with the change in `note`:
   ```json
   [
     {"id": "A-S1", "db": "scopus", "query": "<original>", "note": "baseline"},
     {"id": "A-S1~ti-pain", "db": "scopus", "query": "<pain concept in TITLE(), rest TITLE-ABS-KEY>", "note": "title-anchor pain"},
     {"id": "A-S1~no-touch*", "db": "scopus", "query": "<without touch*>", "note": "drop noisy term touch*"},
     {"id": "A-S1~w3", "db": "scopus", "query": "<wearable W/3 (vibrat* OR compress*)>", "note": "proximity"},
     {"id": "A-S1~ti-pain~recall", "db": "scopus", "query": "(<variant>) AND DOI(10.1/x OR 10.2/y)", "note": "recall: 2 known papers"}
   ]
   ```
2. **(network)** `python3 lit-review/scripts/lit_search.py --queries lit-review/query_variants.json --out lit-review/exports/_variants --count-only`
3. Read `lit-review/exports/_variants/search_log.csv`; tabulate per variant: hits, % reduction vs baseline, recall hits / known papers.
4. Propose the best single change or combination as a before/after pair (full strings as wrapping text, counts, rationale, recall result). Only after approval, put the new query into `queries.json` under a new id (never edit an already-run query in place) and note it in the protocol.

Recall-check syntax (count must equal the number of known papers the database indexes; check the known papers' own counts with the baseline query first):
- PubMed: `(<query>) AND (12345678[pmid] OR 23456789[pmid])` or `"10.1/x"[doi]`
- Scopus: `(<query>) AND DOI(10.1/x OR 10.2/y)`
- Web of Science: `(<query>) AND DO=(10.1/x OR 10.2/y)`
- IEEE: `(<query>) AND ("Document Title":"exact title words")` - approximate.

Reduction levers, in order of usual recall cost (lowest first):
1. Remove or qualify ambiguous synonyms that bring in other fields (find them from samples: which term matched in irrelevant records).
2. Restrict fields to title/abstract/keywords (not "all fields" / full text).
3. Title-anchor the broadest concept (e.g. pain in title, device terms in title/abstract).
4. Proximity instead of AND between two concepts (`W/3`, `NEAR/3`, `[tiab:~3]`).
5. Apply the protocol's own eligibility limits in the query: years, language, document type, humans.
6. Exclude clear noise with NOT (e.g. `NOT (animals[mh] NOT humans[mh])`) - only when the samples show it is noise.
7. Drop a low-yield database or query (from B: nothing unique and relevant).
8. Split the question and prioritise sub-questions (screen the core group first).

## B. Precision sampling

1. **(network)** `python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --out lit-review/exports --sample 50 --sample-above 1000` - counts every query and samples only the big ones, in one run (usually already done in the run-search count step). Records land in `lit-review/exports/_samples/` (spread across the whole result list, not just the top).
2. `python3 lit-review/scripts/build_corpus.py lit-review/exports/_samples --out lit-review/samples.csv` (offline, no --enrich; PubMed/IEEE samples have abstracts, WoS none).
3. Title-screen it with `rank_helper.py export lit-review/samples.csv --stage title --batch-size 150 --out lit-review/rank_batches/samples`, score, `apply --stage title`.
4. `python3 lit-review/scripts/rank_helper.py by-source lit-review/samples.csv --stage title --count-mid` -> precision per query. Projected relevant per query = hits x precision. With 50 records the estimate is rough (about +/-14 percentage points at 50%); say so.
5. Also note which terms matched in the irrelevant records - they feed lever A1.

## C. Pre-filter rules

Write `lit-review/screening_rules.json` from the protocol (see the docstring of `prefilter.py` for the format): `year_from/to`, `exclude_types` (editorial, letter, erratum, comment, retraction, news...), `exclude_title_patterns`, `concepts` (from the protocol's concept table, truncated forms), `require_concepts` (usually the single most essential concept), `concept_miss_action` ("flag" by default; "exclude" only with the user's agreement and never for systematic reviews).

`python3 lit-review/scripts/prefilter.py lit-review/corpus.csv --rules lit-review/screening_rules.json --dry-run` - show the counts, adjust, then run without `--dry-run`. Spot-check 10 excluded records' titles before relying on a rule.

## D. Prioritised screening and stopping rule

- Export in keyword order (the default when `kw_score` exists): `rank_helper.py export ...`.
- After each applied batch: `rank_helper.py yield lit-review/corpus.csv --last 3 --min-records 100`.
- When it prints STOPPING RULE MET, report the yield table and ask the user. If they agree: `rank_helper.py stop lit-review/corpus.csv --reason "<rule, batch, date>"`.
- For extra safety, before stopping, screen one random batch from the remaining records (`export --stage full --order random --limit 40 --prefix check`); if it contains any score-3, continue instead.

## E. Parallel helpers (subagents)

See the rank-relevance skill for the exact procedure (prompt contents, QC). Rules: up to 4 at a time; propose it with the batch count and ask once per project (a yes covers later screening in that project - log it); each helper returns JSONL only; Claude writes and applies the files (`apply --by subagent`) and runs a blind QC sample.

## F. Priority pass

When core (score-3) papers are more than the user wants to read in full:
1. Categorise the shortlist first (H, small-set mode) - dropping a category is often all that is needed.
2. Otherwise propose ONE narrower criterion taken from the research question (e.g. "evaluates a device or garment on people with pain", "reports a pain outcome"), not a new rubric for the user to write.
3. `rank_helper.py export lit-review/corpus.csv --stage priority` (score-3 records, with their first-pass reasons); write JSONL `{"id": "...", "priority": 3|2|1, "reason": "..."}` where 3 = meets the criterion clearly; `apply --stage priority`.
4. Show the counts ("62 core papers: 24 meet the criterion clearly, 21 partly, 17 not") with examples from each level, and offer: keep priority 3 + 2 / keep only priority 3 / keep all - mark as recommended whichever lands closest to a list the user has accepted before in this project (volume log), otherwise priority 3 + 2.
5. `rank_helper.py top lit-review/corpus.csv --min-score 3 --sort-by priority --max-n <resulting count> --out lit-review/shortlist.csv`. `--topic A B` restricts the shortlist to those topics; for a per-topic cap, show the counts per topic (`rank_helper.py stats`) and agree the numbers with the user first.

## G. Tiered summaries

Propose the split with numbers: full summaries for full-text score 3 (then high claim strength or contribution, priority 3, the strongest category), short extractions (same front matter, the bottom line and one assessment sentence, `depth: short`) for the rest - e.g. "18 full + 34 short, about half the reading time of 52 full summaries". Both compile into the same evidence table, and a short one can be upgraded later.
