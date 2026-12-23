---
name: chase-citations
description: Citation chasing (snowballing) from the shortlisted papers through OpenAlex - backward (the references the shortlisted papers share) and forward (newer papers citing them, filtered by the project's topic terms) - adding only works not already in the corpus, which then go through the same screening. Use when the user says "citation chasing", "snowballing", "check the reference lists", "who cites these papers", "forward / backward citations", "find papers the searches missed", or after the first shortlist of a review (rank-relevance) before retrieving PDFs.
---

# Chase citations from the shortlist

Database searches miss papers that use other words, older papers and papers in journals the databases do not index. Chasing the shortlisted papers' references (backward) and the papers citing them (forward) finds many of them.

Script: `lit-review/scripts/citation_chase.py` (if missing or outdated, copy the scripts as described in the setup-keys skill, "Scripts in the project"). It uses the internet (OpenAlex, with `EMAIL` and the optional `OPENALEX_API_KEY` from the key file), so apply the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands). Write the filter, then read the outputs.

When: after rank-relevance has produced `lit-review/shortlist.csv`, before retrieve-pdfs or [at the same time](../run-search/SKILL.md#steps-that-can-run-at-the-same-time). Offer it once per review, in the rank-relevance report ("chase citations from these 54 papers? it finds relevant papers the database searches missed"). For systematic reviews it is expected - recommend it.

## 1. Forward filter

Citing works are usually far too many to screen (thousands for a well-cited shortlist), so the forward chase keeps only works whose title/abstract match `lit-review/chase_filter.json`. Draft it from the protocol's concepts. It needs one rule with the most specific concept's terms, alone (e.g. the structure or intervention the question is about). Add rules for the broader combinations the question needs (e.g. a stimulus term together with one of the outcome terms). The format is in the script's docstring (same term syntax as `categories.json`).

Show the rules as one short block ("these decide which citing papers are kept - change anything?"), then write the file. Log the filter in the protocol's search log. For systematic reviews, say that the forward filter is a keyword triage of citing works and must be reported as such.

Backward settings you choose yourself (mention in passing):
- `--min-cites 2` - a reference shared by at least two shortlisted papers. Use 1 for shortlists under ~30 papers.
- `--direction backward` - if the user only wants reference lists checked.

## 2. Run

Run in the selected mode: `python3 lit-review/scripts/citation_chase.py` (add `--min-cites 1` or `--direction ...` as chosen). It takes a few minutes for ~100 seeds.

It writes, into `lit-review/exports/`:
- `C-chase_backward.ris`, `C-chase_forward.ris` - works not already in the corpus, matched by DOI, PMID or title.
- `C-chase_log.md` - seeds found, reference and citation counts, matches per filter rule, new records.

Then read `C-chase_log.md`. Seed papers "not found" in OpenAlex are usually old or non-English papers without a DOI. List them, so the user can check those reference lists by hand if they matter.

## 3. Merge and screen

1. Rebuild the corpus offline (run-search step 6, without `--enrich` unless many new records lack abstracts - then run the `--enrich` command in the selected mode): `python3 lit-review/scripts/build_corpus.py lit-review/exports lit-review/manual --out lit-review/corpus.csv`. The chase records carry `databases: OpenAlex citation chase` and their OpenAlex type (editorial, erratum, letter ...).
2. Re-run the pre-filter so the new records get eligibility rules and keyword scores (`prefilter.py`, manage-volume strategies C - category exclusions are kept). If categories were used, re-run `categorise.py assign` and check the new records' categories.
3. Screen the new records with rank-relevance: they are the only unscored ones, so export picks them up. Then refresh the shortlist with `top` as before.
4. `rank_helper.py by-source lit-review/corpus.csv` shows how many relevant papers came from the chase. Report it in the standard format (manage-volume `references/status-report.md`), e.g. "**Citation chase: 1,158 new records, 38 core papers added (shortlist 139 -> 177)**". The count of core papers found only by chasing also tells the user how well the searches worked.

A second round (chasing from the newly added core papers) is rarely worth it. Offer it only if the first round added many core papers (more than ~15% of the shortlist).
