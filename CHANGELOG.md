# Changelog

## Unreleased - 2026-11-17
- Codex support: the repository is now also a Codex marketplace (`.agents/plugins/marketplace.json`) with a
  Codex manifest at `plugins/lit-review/plugin.json`. Skills and scripts are unchanged. `build.sh` checks the
  Codex manifest's name, version and description match the Claude one and leaves it out of the desktop package.

## 0.7.4 - 2026-10-16
From the apparent-motion project's Q1/Q2 PDF retrieval (ISSUES #22).
- `fetch_pdfs.py`: each online source is asked once per paper and recorded in a new `asked` column, so a
  `--sources zotero library` run no longer blocks the online lookups of a later full run (before, it
  marked papers `missing` and the next run skipped Unpaywall/OpenAlex/Europe PMC/Elsevier for all of
  them). `--retry-missing` now means "re-ask sources that already said no".
- Zotero: every item matching a paper's DOI/title is checked, so a PDF under one of several duplicate
  items is found; duplicates are listed for merging. PDF attachments with no parent item (Connector
  saves from a PDF tab, e.g. `main 2.pdf`) are matched by DOI/title on their first page
  (`in_library = unattached`, listed in `attach_to_zotero.md`). The local-API index is rebuilt every run
  (the local API has no `/deleted`, which gave an HTTP 404 warning on every run).
- New downloads for papers Zotero does not have are staged in `lit-review/pdfs/` for the manual RIS import
  too, not only with `--push-zotero` (Zotero 7's import copied files already in the linked folder a
  second time). Leftover copies from earlier versions are reported, never deleted.
- `zotero_import.ris`: authors written "Family, Given" (OpenAlex and IEEE give "Given Family", which Zotero
  stored as single-field names); papers still without a PDF are included as metadata-only items, for one
  import and then Find Available PDF. `citation_chase.py` and the IEEE search now write "Family, Given".
- `missing_pdfs.md`: a "Download by hand" section (APS, behind Cloudflare), the rest grouped by publisher
  with hints (Pain/Wolters Kluwer: swap `/fulltext/` for `/pdf/`), and conference abstracts listed apart.
- Records marked `record_format = abstract-only` (new optional `"format"` key in screening JSONL, or
  `rank_helper.py mark`) are not looked for; `--include-abstracts` overrides.
- Library-folder matching accepts titles cut short in the file name (`... - Neural coding and perceptual d.pdf`).
- Elsevier: the text-only full text (no figures) is named in the note and never counted as a PDF.
- `_publishers.py`: ScienceDirect `pii/<PII>/pdfft` (PII from Crossref, cached in `pdfs/.crossref_pii.json`),
  PNAS and Springer verified on real papers; Wiley `pdfdirect` removed (failed); moved journals (Pain,
  Eur J Pain) and Oxford get the DOI link only.
- `open_papers.py`: `--batch N` opens the next N papers not opened before and exits (no `input()`, for
  Claude); papers grouped by publisher; `--ids` accepts space- or comma-separated ids in one argument
  (zsh does not split an unquoted `$ids`); duplicate Zotero items checked in `--check-zotero`.
- `build_corpus.py`: the title key maps British to US spelling (fibre/fiber, anaesthetic/anesthetic,
  -ise/-ize ...) on top of case, accents and hyphens; records that now merge are reported instead of
  stopping the rebuild. Tested on the Q1 exports: 4 new merges, all genuine.
- Scripts that need `requests` stop with a message naming the Python they ran under (macOS system
  `python3` vs conda). `fetch_pdfs.py` prints the scripts' version; skills check the project copy of the
  scripts against the plugin's before every script step, not only at setup.

## 0.7.3 - 2026-10-02
- `fetch_pdfs.py`: papers with a free open-access copy that the script cannot download (typically
  PubMed Central, which answers scripts with a check page) are marked `OA-BLOCKED` and listed first in
  `missing_pdfs.md` with the free-copy link, instead of being lumped with "no OA copy".
- New `--inbox DIR` (e.g. `~/Downloads`): PDFs saved there in the last `--inbox-days` days are matched by
  DOI/title and moved into the library; other files are left alone. Removes the need for the Zotero
  Connector or the in-app browser's "Save as" window for these papers.
- New `--push-zotero`: imports the papers Zotero lacks (metadata-only for those without a PDF) into the
  collection selected in Zotero via its local `/connector/import`, no Import dialog; asks first.
  Tested on Zotero 10.0.4: the import does not trigger PDF lookup (user runs Find Available PDF), and an
  `L1` link to a file already inside the linked folder makes a second, renamed copy, so new files are
  staged outside it and Zotero copies them in once.
- `dois_to_add.txt` is no longer written. `--push-zotero` stops unless the Zotero check works in the run
  (otherwise it could create duplicates); Unpaywall URL order restored (direct PDF first).
- retrieve-pdfs: the magic-wand route removed (single-line box); browser route reordered (Chrome to
  Downloads, then `--inbox`; Zotero Connector last).

## 0.7.2 - 2026-09-30
- New skill chase-citations + `citation_chase.py` (from a project run): backward (references shared
  by >= N shortlisted papers) and forward (citing works) chasing via OpenAlex; the forward filter
  is per project (`lit-review/chase_filter.json`, categories.json term syntax) instead of
  hard-coded terms; works already in the corpus are skipped (same DOI/title matching as
  build_corpus); OpenAlex types kept so the pre-filter can exclude editorials/errata; stops when no
  seed is found; redirects not followed with the API key. literature-review and rank-relevance
  offer it after the first shortlist.

## 0.7.1 - 2026-09-30
- New entry skill literature-review: triggers on plain requests such as "search academic literature
  to find what people have proposed about ..." or "find papers on ...", checks the project's state,
  recommends a full review or a quick scan, and hands over to the right step. formulate-queries
  triggers on "literature search" too. Previously a request like that triggered no lit-review skill.
- Shorter plugin description (the desktop app allows at most 500 characters); build.sh now checks
  the plugin description, the version match and each skill's front matter before packaging.

## 0.7.0 - 2026-09-26
- New skill setup-library + `library_setup.py`: records per project (`lit-review/library.json`,
  git-ignored) which reference manager is used, stored vs linked files, the linked-files folder,
  the file-naming scheme, collection, extra PDF folders and library proxy; `detect` reads Zotero's
  own settings (including ZotMoov / Attanger / ZotFile). No folder paths are hard-coded;
  `ZOTERO_STORAGE_DIR` moved out of the key file (issues 1, 17).
- `fetch_pdfs.py`: new `library` source (library folders, by file name; `--deep-scan` by first
  pages); Zotero via Web API or the local API; linked files with `attachments:` paths are now
  resolved; PDFs already in the library are referenced where they are, never copied (issue 18);
  new PDFs are saved into the linked-files folder with the user's naming scheme; writes
  `lit-review/zotero_import.ris` (new items with PDF links, skipping items already in Zotero),
  `attach_to_zotero.md`, `dois_to_add.txt`; `--offline`, `--mark-imported`, `--root NAME=PATH`.
  `pdf_status.csv` now has root / path / in_library columns (old files are converted) (issues 5, 16).
- New `open_papers.py`: opens missing papers in the user's own browser (direct publisher PDF
  links, proxy prefix), one at a time or in groups, optional Zotero local-API check (issues 13, 15).
  retrieve-pdfs prefers Claude in Chrome over the built-in browser and documents Zotero's
  Add Item by Identifier + Find Available PDF route (issues 4, 14).
- New skill appraise-evidence + `claims.py`: full-text relevance score (new `fulltext` stage in
  `rank_helper.py`, abstract score kept, change recorded), claims, paper-to-claim links with
  direction, method, relative strength and unique contribution, combined strength per claim
  (issues 9-12).
- summarise-articles: bottom-line-first template separating what the data show, what the authors
  conclude and Claude's assessment; abbreviations spelled out; brief method explanations with a
  shared `glossary.md`; `compile_summaries.py` groups by claim and writes a combined `ALL.md`
  that opens with the glossary (issues 3, 6, 7, 8).
- One standard status-report format for all skills (manage-volume `references/status-report.md`)
  (issue 2).
- Fixes: `build_corpus.py --enrich` sent the OpenAlex API key to CrossRef; `pdf_to_text.py` now
  reports unreachable/failed PDFs and exits with an error; `rank_helper.py qc-compare` read
  priority-stage files wrongly; user agent took its version from a hard-coded string.
- Fixes from the full review of 0.7.0 (before release):
  - fetch_pdfs: missing papers are always re-checked in Zotero and the library folders; network/server
    errors give status `retry` instead of a permanent "missing"; a Zotero index failure stops the run
    (no unchecked import file); deleted Zotero items are dropped from the index; items offered for
    import are re-checked; `.PDF` files found; status saved after every record; no second copy of
    Zotero-stored files in the linked folder; `dois_to_add.txt` leaves out items Zotero already has;
    library files Zotero does not link to are offered for attaching.
  - build_corpus: refuses to write when records with decisions would disappear (`--allow-drop`);
    stops on unreadable .bib (no bibtexparser) or empty-result files; reads RIS saved as .txt;
    same title + year with different DOIs are no longer merged; Scopus/WoS document types kept
    (so the pre-filter can exclude editorials, letters, errata).
  - lit_search: early-ended downloads stay `.part` and are retried; PubMed query errors reported;
    Scopus STANDARD view flagged; redirects never followed with keys; non-zero exit on failures.
  - rank_helper: stopping-rule batches no longer merge across re-exports; title-stopped records not
    re-exported; `--include-excluded` respects title decisions; fulltext QC reads the text; `apply`
    exits with an error when lines are skipped.
  - _keys: key files with a BOM or `KEY="value" # comment` read correctly; a missing
    RESEARCH_APIS_ENV file is an error. keys_setup `new` also opens the file for empty lines left
    from before. pdf_to_text: one damaged PDF no longer stops the batch. compile_summaries: stops
    on unknown claim ids or duplicate summary ids. open_papers: uses the default browser unless one
    is set; Zotero check matches by DOI/title.

## 0.6.0 - 2026-09-25
- Key setup is now per project and assumes no fixed location: `keys_setup.py` finds existing
  key/.env files (names only), points the project at one (`lit-review/.keyfile`), or creates a
  new file by copying an old one (`--from`), or a fresh file with empty `KEY=` lines opened in
  your text editor (`--ask` for hidden typed input instead). Replaces setup_keys.sh.
- `_keys.py` reads only the project's chosen file (or `RESEARCH_APIS_ENV` as an override).
- Fixed `.gitignore`, which accidentally excluded the plugin folder from the repository.

## 0.5.1 - 2026-09-25
- setup-keys: checks for an existing key file first instead of asking for keys; recommends
  migrating from an existing project .env.
- setup_keys.sh: migrates only the keys lit-review uses (lists skipped ones; --all copies everything).
- check_keys.py: tells you how to create the key file when none is found.

## 0.5.0 - 2026-09-25
First version in this repository.
- Skills: setup-keys, formulate-queries, run-search, manage-volume, rank-relevance, retrieve-pdfs, summarise-articles.
- Hand-off mode: steps that need API keys or internet run in the user's own Terminal; Claude runs offline steps.
- Volume management without upfront limits: real counts, effort, category breakdowns, recommendations.
- Fixes from a full review: stable record ids, enriched abstracts kept on rebuild, robust PDF validation,
  per-query search logging, no project .env reading, Excel-resaved CSV support.
