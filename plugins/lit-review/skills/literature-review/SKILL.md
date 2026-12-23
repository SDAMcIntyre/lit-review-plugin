---
name: literature-review
description: Front door of the lit-review workflow. Use whenever the user wants academic literature found, gathered or reviewed on a topic - e.g. "search the literature for ...", "search academic literature to find what people have proposed about ...", "find papers / studies / research on ...", "what does the research say about ...", "what has been published on ...", "review the evidence for ...", "do a literature search / review / scoping review on ...", "collect the papers on ...", "what are the proposed functions / mechanisms / theories of ..." - or to continue an existing lit-review project ("where are we with the review", "next step"). Checks the project's state, recommends a route (full searchable, reportable review vs a quick scan) and hands over to the right step. Not for explaining a topic from Claude's own knowledge when no literature search is asked for.
---

# Literature review - start here

The user wants the literature on a topic. This skill decides where to start and hands over to the
step skills. It does no searching itself.

For a full review, apply the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands) before setup or any search command.

## 1. Check whether a review is already underway

The workflow keeps its files in `lit-review/` inside the project folder.

- If the user is continuing an existing review and its project is accessible, read its recorded scope and progress. State where it stands and resume the first unfinished step below, or the step the user explicitly requested. Do not ask them to choose a review route again.
- If the user is continuing an existing review but the project is inaccessible or unclear, ask which folder to open and wait. Resume from its recorded state once available.
- For a new review, choose the route using section 2 before asking for a project folder. An empty `lit-review/` directory alone does not establish an existing review.
- Once an existing or newly chosen full review has a project, compare its `lit-review/scripts/VERSION` with the plugin's `scripts/VERSION`. If the project copy is older, update it as described in setup-keys and report the update.

| Present in `lit-review/` | Next step |
|---|---|
| nothing, or no `.keyfile` | setup-keys, then setup-library |
| no `library.json` | setup-library |
| no `protocol.md` / `queries.json` | formulate-queries |
| queries but no `corpus.csv` | run-search |
| corpus, screening unfinished (`rank_helper.py stats`) | rank-relevance (manage-volume at check-ins) |
| `shortlist.csv`, no `exports/C-chase_log.md` (and not declined in the protocol) | chase-citations (offer once) |
| `shortlist.csv`, no `pdfs/pdf_status.csv` | retrieve-pdfs |
| Zotero configured and found PDFs still staged or attachment status unverified | retrieve-pdfs, [Zotero handoff](../retrieve-pdfs/SKILL.md#2-get-the-new-items-into-zotero) |
| PDFs, no `fulltext_score` in the shortlist / no `claims.json` | appraise-evidence |
| claims, no `summaries/ALL.md` | summarise-articles |

The table gives the order when steps depend on each other. Citation chasing and PDF retrieval can run [at the same time](../run-search/SKILL.md#steps-that-can-run-at-the-same-time).

Read the Zotero attachment status in `pdfs/pdf_status.csv` on resumption. A status file alone establishes neither completed retrieval nor completed filing. If the user asks for appraisal, available staged PDFs can be appraised while the filing step stays pending.

## 2. New review: establish the route before starting

Restate the request as a one-sentence research question using the user's scope. Named aspects become concepts or topic groups in formulate-queries.

If the user has already clearly chosen a full review or a quick scan, follow that choice. Otherwise, ask which route they want and **wait for their answer before searching, starting setup, or handing off to another skill**. Use an interactive question tool if available. Otherwise, ask in chat and end the turn so they can reply. A request to use lit-review, a missing project folder, and a projectless chat do not choose a route. If no route fits the request, say so and ask; do not invent one.

Offer both options and put the better fit first:

- **Full review:** documented database searches, deduplication, screening, citation chasing, full-text retrieval, evidence appraisal and summaries. Recommend this when the user needs coverage or a reportable search, or when unsure.
- **Quick scan:** a focused in-chat search for key papers with links, suitable for orientation, followed by full-text retrieval for those papers. Cite each paper with its DOI or link.

**PDF retrieval is mandatory on every route.** Run retrieve-pdfs before reporting findings or conclusions. In the output, label every paper read only as an abstract "abstract only", and do not present its methods or results as checked against the full text.

After the user chooses a full review, ask for a project folder if no suitable one is connected. Explain that it stores the search and screening records for resuming and reporting. Wait for the folder before setup. A quick scan's search can proceed without a project folder, but ask for one before PDF retrieval, which stores its records there.

## 3. Hand over

For a full review, continue straight into the next step skill from the table, passing on the research question and the aspects the user named. Do not make the user ask again. Follow the manage-volume decision rules throughout, and report each step in the standard format (manage-volume `references/status-report.md`).

For a quick scan, do the search in the conversation, then save the key papers as `lit-review/shortlist.csv` (`id`, `title`, `doi`, `pmid`) and run retrieve-pdfs (it runs setup-library first if needed). Read the PDFs found, then write the overview. The other full-review steps are not required.
