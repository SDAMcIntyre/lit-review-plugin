---
name: run-search
description: Runs or provides the shell commands for literature database queries through their APIs (PubMed, Scopus, Web of Science, IEEE Xplore), then checks the results and builds one de-duplicated corpus CSV with abstracts, merged with manual exports (ACM, CINAHL...). Use when the user says "run the searches", "run my queries", "get hit counts", "download the results", "merge and deduplicate", "build the corpus", or "fill in missing abstracts".
---

# Run searches and build the corpus

## Choose how to run commands

Before the first command, check whether this session has a shell tool that can run in the actual review project. Use session context and, if needed, a harmless working-directory or file check to distinguish a code session with project access from an isolated shell. Check access to any required local service, network or folder when that step needs it. Make this determination yourself and recheck when the required access changes.

- **Code session:** Run authorised commands yourself using the shell, from the project directory. Verify the exit status and expected outputs and continue. Use the platform's approval mechanism when required. For interactive secret entry or sign-in, leave that interaction to the user and resume afterwards.
- **No suitable shell or access:** Offer to continue in a code session, or give one complete copy-paste command block that starts in the project directory. Explain the specific limitation if a command was blocked.

Follow the [Python environment check](../setup-keys/SKILL.md#python-environment) before running the first Python command. Prefer the dedicated environment and use `conda run -n lit-review python ...` or its Python directly.

Only the scripts may read credential values. Never open, print, copy or ask the user to paste a key file or an environment file in chat. Existing scope and approval decisions still apply, including before a large download or an import into Zotero.

### Steps that can run at the same time

In a code session, run steps at the same time when neither needs the other's output and they do not write to the same files. Do not ask first; say in one line what is running. Check each step's exit status and outputs separately: if one fails, report it and let the other finish.

- **PDF retrieval and citation chasing** can run together once `shortlist.csv` exists and the user has agreed to the chase and its forward filter. Both only read `shortlist.csv`; retrieval writes to `pdfs/` and the user's library, the chase to `exports/`. Do not rebuild the corpus or refresh the shortlist until both have finished. If the chase adds papers to the shortlist, run retrieval again: it looks only for PDFs it does not have yet.
- Keep steps in order when one feeds the next (search, corpus, screening, shortlist), and never run two copies of the same script on the same output folder.

## How to hand over a command

- Give one copy-paste block that starts with `cd "<project path on the user's computer>"` (the real path, quoted - it often contains spaces), then the command(s). Add the environment activation first if the project uses one (e.g. `conda activate <env>`; check the project's CLAUDE.md/README).
- Say in one line what it will do and roughly how long it takes, and what to do if it asks nothing / fails.
- Ask the user to reply "done" (or paste the last lines if something failed). Then read the output files yourself - do not ask the user to copy results into the chat.
- Batch commands so the user runs as few blocks as possible.
- The commands are for macOS/Linux. If the user is on Windows, use `py -3` instead of `python3` (and Git Bash for `.sh` scripts).

## Project layout (shared by all lit-review skills)

```
lit-review/
  scripts/           copy of the plugin scripts (see setup-keys skill, "Scripts in the project")
  .keyfile           path of the key file (setup-keys)            - git-ignored
  library.json       where the user's papers live (setup-library) - git-ignored
  protocol.md        research question, criteria, rubric, claims (formulate-queries skill)
  queries.json       queries to run
  exports/           API results: <id>.nbib (PubMed) / <id>.ris + search_log.csv; C-chase_*.ris + C-chase_log.md
  chase_filter.json  forward citation-chase filter (chase-citations)
  manual/            user's manual exports (.ris / .bib / .nbib)
  corpus.csv         merged, de-duplicated records - later steps add columns to it
  shortlist.csv      ranked shortlist (rank-relevance)
  pdfs/              pdf_status.csv (where each PDF is), missing_pdfs.md; PDFs only without a library
  zotero_import.ris  new items + PDF links for Zotero (retrieve-pdfs)
  text/              extracted full text
  claims.json  claim_links.csv  claims_table.md   (appraise-evidence)
  glossary.md  summaries/  evidence_table.csv     (summarise-articles)
```

## Steps

1. Confirm `lit-review/queries.json` exists (else use the formulate-queries skill) and `lit-review/scripts/` is present and current (if missing or outdated, copy it as described in the setup-keys skill, "Scripts in the project"). If `lit-review/.keyfile` does not exist yet, use the setup-keys skill first.
2. **Counts** - run in the selected mode (one round: counts everything, and already samples the big queries so a follow-up round is rarely needed):
   `python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --out lit-review/exports --sample 50 --sample-above 1000`
   (use the review type's query check-in point from manage-volume `references/defaults.md` for `--sample-above`; plain `--count-only` when only re-checking counts)
   Then read the last rows of `lit-review/exports/search_log.csv` (status `counted` / `sampled`) and report counts in a small table. Add the estimated corpus size and screening effort. If a check-in point is passed (manage-volume skill), follow it before any download - typically precision samples of the big queries in the same Terminal round as the counts, then categories and a variant sweep.
3. **Download** - run in the selected mode:
   `python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --out lit-review/exports --skip-existing`
   Add `--id X Y` for specific queries; add `--max N` or `--yes` only after the user approves a large download. The script never waits for keyboard input, and exits with an error when any query did not complete.
4. **Check** `lit-review/exports/search_log.csv`: `http_401/403` usually means off-campus for Scopus/WoS (suggest VPN and re-run those ids); `ok_short(got/n)` - a handful fewer records than reported, which databases often do (fine); `partial(got/n)_kept_as_part` - the database stopped returning records early; the records are kept as `<id>.ris.part` (not used by the corpus) and the same command with `--skip-existing` retries it - if it stays short, split it by `date_from`/`date_to`; `(Scopus STANDARD view: no abstracts ...)` - Scopus was reached from a non-entitled network (enrichment fills most abstracts; re-run on campus/VPN for full records); `error: ...` - the download broke off; the incomplete `<id>.ris.part` is ignored and re-running the same command (with `--skip-existing`) retries it; `missing_key ...` - see the setup-keys skill; `partial_pubmed_10k_limit` - split by `date_from`/`date_to`; `over_max(...)` - not downloaded, awaiting a decision.
5. Remind the user of any manual databases in `protocol.md` and to save those exports in `lit-review/manual/`. If the Claude in Chrome tools respond (the user's own Chrome, where they are signed in to the library), offer to open each manual database's search page with the string ready; the user runs the export. Otherwise give the strings and links.
6. **Corpus + abstracts** - run in the selected mode (needs internet for the abstract lookup):
   `python3 lit-review/scripts/build_corpus.py lit-review/exports lit-review/manual --out lit-review/corpus.csv --enrich`
   Enrichment queries OpenAlex then CrossRef only for records without abstracts; for thousands of records it can take a while - say so. If new exports arrive later and abstracts are already filled, Claude can rebuild offline without `--enrich`. Re-running keeps columns already added (scores, notes), matched by id/DOI/title.
7. **Report** from `corpus.csv`: records loaded vs unique, abstract coverage, records per database (the `databases` column). Add a dated line to the protocol's search log notes.
8. **Check-in**: tell the user the corpus size with the screening effort it implies (`rank_helper.py effort`). If it passes a check-in point, continue with the rank-relevance funnel (pre-filter, then a category breakdown the user can drop groups from) - do not ask the user for a target number.

## Notes

- De-duplication: exact DOI, then PMID, then normalised title + year. Similar-but-not-identical titles are kept; if the user wants fuzzy de-duplication, compare candidate pairs by title similarity and ask before merging.
- WoS returns no abstracts and Scopus returns them only from an entitled network - expected; enrichment covers most of the gap. Records still lacking abstracts can be ranked on title and flagged.
