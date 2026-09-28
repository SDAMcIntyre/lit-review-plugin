# Status report format (every lit-review skill)

Use this one format for every report at the end of a stage: search counts, corpus built,
pre-filter, a screening session, the shortlist, PDF retrieval, appraisal, summaries. The user
should be able to read it in about 20 seconds and know what happened and what is next.

```
**<Stage>: <the result in one line>**

- Done: <what was run, in one line>
- <number> <what it counts> (<comparison: "of 52", "down from 2,340", "last time 38">)
- <number> ...            (2-5 lines, or a small table when comparing groups)

What it means: <one or two sentences - effort ahead, how far to trust the numbers,
anything surprising>

Next: <what happens next>
   - or -
Decision needed: <one question>. Recommended: <option> - <its consequence in numbers>.
Other options: <option> - <consequence>; ...
```

Example:

```
**PDF retrieval: 41 of 52 papers found; 11 need you**

- Done: searched your Zotero library, then open-access sources (Unpaywall, OpenAlex,
  Europe PMC) and Elsevier's subscription service
- 33 already in your Zotero library, 8 new open-access copies saved to your Papers folder
- 11 not found (6 Wiley, 3 Springer, 2 others)

What it means: the 11 are subscription papers; with your library login they take about
10 minutes to save with the Zotero Connector.

Decision needed: how to get the 11? Recommended: open them from Terminal with
open_papers.py - one click on the Connector each. Other options: I open them in Chrome
for you; you download them yourself from the list.
```

Rules:

- Bottom line first: the bold first line carries the result; the rest supports it.
- Plain language. Say "papers not screened yet", not "unscored eligible records". Name a file
  only when the user needs to open it.
- Spell out every abbreviation at its first use in each report ("randomised controlled trial
  (RCT)"), except PDF and DOI.
- Every number comes from the files just read, with its unit and a comparison. Mark estimates
  with "about".
- One decision per report, recommendation first, each option with its consequence in numbers
  (manage-volume decision rules).
- Progress updates inside a stage are one line: "Batch 7 of 25 done - 142 screened, 9 core so far."
