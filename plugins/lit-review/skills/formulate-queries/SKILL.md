---
name: formulate-queries
description: Turns a research question into a search protocol and database-specific Boolean queries (PubMed, Scopus, Web of Science, IEEE Xplore, plus manual strings for ACM, CINAHL, PsycINFO, Google Scholar), saved as a queries.json the search script can run. Use when the user says "formulate search queries", "build a search strategy", "turn my research question into queries", "which databases should I search", "refine this query", "add synonyms", "what search terms should I use", or starts a new literature review, scoping review, systematic search or literature search on a topic (the literature-review skill routes plain "find papers on ..." requests here).
---

# Formulate search queries from a research question

Produce two files in the project's `lit-review/` folder (create it if missing):

- `protocol.md` - the research question, concepts, inclusion/exclusion criteria, databases, the ranking rubric and a log of volume decisions. Every later lit-review skill reads this file, so keep it current.
- `queries.json` - one object per query, run by the run-search skill.

## 1. Pin down the question

Read `lit-review/protocol.md` if it exists and continue from it. Otherwise ask only for what cannot be inferred (AskUserQuestion when available, one round):

- the research question in one sentence (if not already given)
- the review type - scoping, narrative, rapid or systematic (it sets sensible defaults for everything else); put the type that best matches how they describe the project first, marked as recommended
- known key papers, if they have any in mind (optional; they become recall checks)

Then DRAFT the rest yourself and show it as one short block to correct, rather than asking open questions: eligibility (default: peer-reviewed journal articles and full conference papers, English, all years, humans unless the question implies otherwise; exclude case reports, editorials, conference abstracts without a full paper), and the databases (PubMed + Scopus + Web of Science for health topics, add IEEE Xplore and ACM for engineering/HCI angles, others only when the topic calls for them). Say "change anything that is wrong - otherwise I'll use this". Do not ask about volume limits here; the manage-volume skill checks in later with real counts.

Break the question into 2-4 concepts with a framework that fits (PICO / PEO / SPIDER / concept A x B x C). Groups of related queries (e.g. one per sub-question) get a letter prefix; keep the user's own labels if they have them.

## 2. Build term lists per concept

For each concept list: controlled vocabulary (MeSH for PubMed, Emtree names if relevant), synonyms, spelling variants (UK/US), truncation roots, abbreviations, and adjacent device/method names. Show the lists in a compact table and ask the user to add missing terms or strike wrong ones - this is where most recall is won or lost, and where their domain knowledge matters most. Mark terms you are unsure about (ambiguous across fields) so they can judge those specifically; the count test in step 5 will show their effect.

## 3. Translate per database

Load `references/database-syntax.md` for field tags, truncation, proximity and API quirks. Rules:

- OR within a concept, AND between concepts; bracket every concept block.
- Search title/abstract/keywords fields, not full text or "all fields" (except IEEE, whose metadata search is narrower).
- Use the same concept logic across databases; only syntax changes.
- Put date limits in `date_from` / `date_to`, not inside the string, so the script handles them per database.
- Databases without an API (ACM DL, CINAHL, PsycINFO, Embase via Ovid, Google Scholar) get a manual string in `protocol.md` with export instructions: save as RIS/BibTeX into `lit-review/manual/`.

## 4. Write queries.json

```json
[
  {"id": "A-P1", "db": "pubmed", "query": "(...) AND (...)", "date_from": "2000",
   "note": "A: wearable x pain, MeSH + tiab"},
  {"id": "A-S1", "db": "scopus", "query": "TITLE-ABS-KEY((...) AND (...))"}
]
```

Valid `db` values: `pubmed`, `scopus`, `wos`, `ieee`. IDs must be unique and file-name safe; the search output files are named after them. Never change a query that has already been run - add a new id (e.g. `A-S1b`) so the log stays truthful.

## 5. Test and iterate with hit counts

Run the count command using the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands): `python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --out lit-review/exports --sample 50 --sample-above 1000` (counts all queries, samples the big ones) - then read the counts from `lit-review/exports/search_log.csv`. Make sure `lit-review/scripts/` exists first (setup-keys skill, "Scripts in the project"). Then:

- Check the known key papers are retrievable (search their titles/DOIs in the same database).
- Report the counts with the estimated corpus size and what it means in screening effort. If a check-in point is passed (manage-volume skill, `references/defaults.md`), follow that skill: usually precision samples of the big queries, a category breakdown of the samples, and a variant sweep with recall checks - all Terminal work bundled into as few commands as possible. Never narrow silently.
- Under ~20 hits: propose broadening (more synonyms, drop the weakest concept).

When proposing an edit, present a before/after pair with the full query string in each, written as normal wrapping text (not a code block), with the hit counts and a one-line rationale. Wait for approval before changing queries.json.

## 6. Record the protocol

Write `protocol.md` using `references/protocol-template.md`. Draft the ranking rubric yourself from the question (3 = core, 2 = supporting, 1 = tangential/exclude, with concrete criteria); the user judges it later on real example papers during calibration (rank-relevance skill) rather than in the abstract now. Record the defaults you chose under "Defaults applied".
