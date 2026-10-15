---
name: literature-review
description: Front door of the lit-review workflow. Use whenever the user wants academic literature found, gathered or reviewed on a topic - e.g. "search the literature for ...", "search academic literature to find what people have proposed about ...", "find papers / studies / research on ...", "what does the research say about ...", "what has been published on ...", "review the evidence for ...", "do a literature search / review / scoping review on ...", "collect the papers on ...", "what are the proposed functions / mechanisms / theories of ..." - or to continue an existing lit-review project ("where are we with the review", "next step"). Checks the project's state, recommends a route (full searchable, reportable review vs a quick scan) and hands over to the right step. Not for explaining a topic from Claude's own knowledge when no literature search is asked for.
---

# Literature review - start here

The user wants the literature on a topic. This skill decides where to start and hands over to the
step skills. It does no searching itself.

## 1. Where is the project?

The workflow keeps its files in `lit-review/` inside the project folder.

- If no project folder is connected to this session, ask the user to choose or connect one (one sentence on why: the searches, screening decisions and summaries are saved there, so the review can be resumed and reported).
- If `lit-review/` exists, read what is there and continue at the first unfinished step (table below). Say in one line where the project stands and what comes next. Do not start again.
- Compare `lit-review/scripts/VERSION` with the plugin's `scripts/VERSION` and update the project copy if it is older (setup-keys skill, "Scripts in the project"); say so in the same line.

| Present in `lit-review/` | Next step |
|---|---|
| nothing, or no `.keyfile` | setup-keys, then setup-library |
| no `library.json` | setup-library |
| no `protocol.md` / `queries.json` | formulate-queries |
| queries but no `corpus.csv` | run-search |
| corpus, screening unfinished (`rank_helper.py stats`) | rank-relevance (manage-volume at check-ins) |
| `shortlist.csv`, no `exports/C-chase_log.md` (and not declined in the protocol) | chase-citations (offer once) |
| `shortlist.csv`, no `pdfs/pdf_status.csv` | retrieve-pdfs |
| PDFs, no `fulltext_score` in the shortlist / no `claims.json` | appraise-evidence |
| claims, no `summaries/ALL.md` | summarise-articles |

## 2. New review: confirm the question and the route

Restate the request as a one-sentence research question, keeping the user's own scope. For example: "What functions have been proposed for Pacinian corpuscles (fast-adapting type II / FA2 / RA2 afferents), including discriminative touch, affective touch, therapeutic and other functions?" The named aspects become concepts or topic groups (formulate-queries), not filters.

Then ask once (AskUserQuestion when available), recommendation first:

- **Full review (Recommended when the user wants coverage - "find what people have proposed", several aspects, or anything they may cite or report)**: database searches through APIs (PubMed, Scopus, Web of Science, IEEE), a de-duplicated corpus, screening against the question, citation chasing from the shortlist, PDFs from their library, appraisal by claim, and summaries. Setup the first time is about 10 minutes (key file, library settings), then it runs in stages across sessions.
- **Quick scan**: a web/Google Scholar search in this conversation for about 10-20 key papers and reviews, with a short overview and links. There is no systematic search, so it is not reportable as one. Good for orientation or to find known key papers to use as recall checks in a full review later.

Use the full review when unsure. If the user picks the quick scan, do it with the available web search tools, cite every paper with its DOI or link, and offer the full review afterwards (the papers found become the protocol's "known key papers").

## 3. Hand over

For a full review, continue straight into the next step skill from the table, passing on the research question and the aspects the user named. Do not make the user ask again. Follow the manage-volume decision rules throughout, and report each step in the standard format (manage-volume `references/status-report.md`).
