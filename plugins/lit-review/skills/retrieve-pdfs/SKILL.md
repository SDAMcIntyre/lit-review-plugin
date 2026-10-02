---
name: retrieve-pdfs
description: Gets full-text PDFs for shortlisted papers the way the user already works - first from their reference library (Zotero, or EndNote/Mendeley/PDF folders), then legal open-access copies (Unpaywall, OpenAlex, Europe PMC), subscription full text via the Elsevier API when entitled, then the user's own browser (Claude in Chrome saving to Downloads, which the script then files; the Zotero Connector only as a last resort), and finally a checklist - saving new PDFs into the user's library with their naming scheme and pushing new items into Zotero without an import dialog. Use when the user says "get the PDFs", "download the full texts", "find the papers in my Zotero", "which PDFs are missing", "add them to Zotero", or "I've saved the PDFs".
---

# Retrieve full-text PDFs

Inputs: `lit-review/shortlist.csv` (from rank-relevance) or any CSV with `id`, `title`, `doi`, `pmid`, plus `lit-review/library.json`. Outputs in `lit-review/pdfs/`:

- `pdf_status.csv` - per record: status (found / missing / retry = a network or server error, asked again next run), source, `root` + `path` (where the PDF is), and `in_library`: yes / import / attach / "yes (no PDF)" / no / n/a.
- `missing_pdfs.md`, `dois_to_add.txt`, and sometimes `attach_to_zotero.md`.
- `lit-review/zotero_import.ris`.

Scripts: the project copy in `lit-review/scripts/`.

**Library first.** If `lit-review/library.json` does not exist, run the setup-library skill before anything else. With a library, PDFs are kept once, in the library: the project records only where each one is, and no copies are made in `lit-review/pdfs/`. Without a library (`manager: none`), PDFs go to `lit-review/pdfs/<id>.pdf`.

Hand-off mode: `fetch_pdfs.py` and `open_papers.py` use keys, the internet or the user's browser, so the USER runs them in their own Terminal (one copy-paste block starting with `cd "<project path>"`, run-search skill). Claude then reads the output files. `fetch_pdfs.py --offline` (library folders and inbox only) and `--inbox-only` Claude may run itself when it can see the library folders (`--root linked=<mounted path>`, setup-library step 6).

Only legal routes: the user's library, open access, the user's institutional subscriptions, or the user downloading themselves. Never use shadow libraries (Sci-Hub, LibGen, Anna's Archive etc.), never bypass paywalls, and never bulk-crawl publisher sites - the scripts do not download from publisher pages.

Before starting, tell the user the shortlist size. If it passes the shortlist check-in point and has not been reviewed yet, offer the category view first (manage-volume skill, option H) - every paper kept here means a PDF to find and a summary to read.

## 1. Automatic retrieval

Hand over: `python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs`

Suggest running it on the campus network or VPN so subscription content (Elsevier) is reachable. With `zotero_access: local-api`, Zotero must be running; if Zotero cannot be read the script stops rather than risk duplicate imports. Every run re-checks Zotero and the library folders for all missing papers, and re-checks items offered for import earlier; the open-access sources are asked again only for `retry` records or with `--retry-missing`.

Per record, in this order, stopping at the first real PDF:

1. **Zotero** - item matched by DOI, then exact title, through the Web API or the local API. Linked files (also `attachments:` paths relative to the base folder) and stored files are used where they are. Stored files that exist only on zotero.org are downloaded (Web API).
2. **Library folders** - PDFs in `linked_dir`, `storage_dir` and `pdf_folders`, matched by file name (title words plus year or first author). Add `--deep-scan` to also match by the DOI or title on the first pages. It is slow the first time on a large library and cached after that; offer it when Zotero is not reachable or for EndNote/Mendeley folders.
3. **Unpaywall** (needs `EMAIL`), 4. **OpenAlex**, 5. **Europe PMC** - open-access copies by DOI/PMID.
6. **Elsevier API** - ScienceDirect PDFs (DOI prefix 10.1016) for subscribed content, only from the campus network/VPN or with `ELSEVIER_INSTTOKEN`. A one-page preview is rejected as "not entitled".

Downloaded files are checked to be real PDFs. They are saved into the linked-files folder with the user's naming scheme when `save_into_library` is on, otherwise to `lit-review/pdfs/<id>.pdf`. Options: `--sources zotero library` to restrict, `--retry-missing` to retry earlier misses (e.g. after connecting the VPN), `--limit N` for a test run, `--root NAME=PATH` when a library folder is mounted elsewhere.

Other publisher APIs (IEEE, Wiley TDM, Springer Nature) give only open-access PDFs or need separate text-and-data-mining agreements; do not attempt them unless the user has such access set up.

When the user says it has finished, read `lit-review/pdfs/pdf_status.csv` and report in the standard format (manage-volume `references/status-report.md`): found per source, how many were already in the library, new files saved, missing.

## 2. Get the new items into Zotero

Do not use Zotero's Add Item by Identifier (the magic wand): its box is single-line, so a pasted list may only take the first DOI. And do not point an import's `L1` link at a PDF that is already inside the linked-files folder: tested with Zotero 10.0.4, Zotero copies it again as a second, renamed file (a duplicate).

**Push (Recommended).** Hand over `fetch_pdfs.py ... --push-zotero` (Zotero running, local API on). It imports every shortlisted paper Zotero does not have, with full metadata, into the collection **currently selected in Zotero** - no Import dialog (Zotero's local `/connector/import`). Tell the user to select the project collection in Zotero first; the script prints the selected collection and asks to confirm (`--yes` skips the question). With `--push-zotero`:

- New downloads are kept in `lit-review/pdfs/` (staged) and given to Zotero in the import; Zotero copies them into the library with its own file naming. The next run finds the items, and deletes the staged copies.
- Papers with no PDF yet are imported as metadata-only items. Importing does **not** make Zotero look for PDFs (tested). Tell the user to select the new items in Zotero > right-click > **Find Available PDF**, then rerun the script. Items are never created twice: only papers Zotero was checked not to have are sent, and sent ids are kept in `pdfs/.zotero_pushed.json`.
- PDFs that were already saved into the linked folder by an earlier run are not linked in the import (it would duplicate them); they end up in `attach_to_zotero.md`.

**Manual import (without `--push-zotero`).** When `lit-review/zotero_import.ris` exists, it holds the items whose PDFs were newly saved and are not in Zotero yet, with metadata and a link to each PDF. Items already in Zotero are left out. **Send it to the user as a file card they can download and open** (e.g. SendUserFile, or the session's present-file tool) - never just name the path. Tell them in the same message:

- Zotero > File > Import... > pick the file.
- Tick "Place imported collections and items into new collection" and rename the new collection to `<collection from library.json>` afterwards.
- File handling: "Link to files in original location" for linked setups (the PDFs are already in the linked-files folder with the right names), or "Copy files to the Zotero storage folder" for stored setups.

These option names are from Zotero 7 and have not been checked against every version - if the dialog differs, ask the user what they see. After the import:

- With `zotero_access` web-api or local-api, the next `fetch_pdfs.py` run finds the items itself.
- Otherwise run `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --mark-imported` yourself (offline) so they are not offered again.
- If the fetch output said Zotero was not checked, warn that the file may contain items the library already has. Zotero's duplicate merge (Duplicate Items) can clean them up.

`lit-review/pdfs/attach_to_zotero.md` lists new PDFs whose item was already in Zotero without a PDF. Send it the same way: the user drags each file onto its item.

## 3. The rest: the user's browser

`missing_pdfs.md` has two parts. **"Free copy exists, but it needs a browser"** comes first: Unpaywall, OpenAlex or Europe PMC know an open-access copy (often PubMed Central), but the site answers a script with a check page instead of the PDF. These need no login and no Zotero Connector. Then the other missing papers.

Prefer, in this order:

1. **Claude opens them in the user's Chrome** (any number up to ~20; check that the Claude in Chrome tools respond - list its tabs). Keep the user's own tabs out of it: ask them to open a new, empty Chrome window first (and close any earlier Claude tab group). Then call the tabs context tool with `createIfEmpty: true` - tested: the tab group is created in that new window, and tabs opened later stay there even when another window has focus. Close the tabs you opened when done. Open each free-copy link (the PMC article page, then its PDF link). Chrome saves a PDF to Downloads without asking unless the user has "Ask where to save each file before downloading" on - check this once. Then hand over `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --inbox ~/Downloads` (add `--push-zotero` if pushing). It reads the first page of PDFs changed in the last 3 days (`--inbox-days`), matches them by DOI or title, moves the matches into the library (or staging), and leaves every other file alone. Do not use the in-app browser for downloads: each download opens a "Save as" window the user must confirm, and it cannot be switched off.
2. **The user downloads them from the list** - the checkbox list in `missing_pdfs.md`, then `--inbox ~/Downloads`.
3. **Subscription papers**: `open_papers.py` (any number; `--tabs 5` opens five at a time, `--check-zotero` with the local API confirms each save) opens each paper at the publisher's direct PDF link when known, else its DOI, through `proxy_prefix`, for the user to save from their signed-in browser.
4. **Last resort: the Zotero Connector** in the user's browser - saves the item and PDF, but often duplicates an item already in Zotero (merge under Duplicate Items). Use it only for papers the routes above cannot get. If a login is needed, the user signs in - never enter credentials. Stop and switch routes if a site blocks automation or shows a CAPTCHA.

Direct PDF links come from the publisher patterns in `scripts/_publishers.py` (Wiley, Springer, Taylor & Francis, SAGE, ACM). They are unverified: if one fails, rerun `open_papers.py` with `--doi-only` and tell the user so the pattern can be fixed.

When the user says they have saved papers, hand over `fetch_pdfs.py ... --sources zotero library --inbox ~/Downloads` (or run `--offline --inbox ~/Downloads` yourself when you can see both folders), then report.

**No library (`manager: none`)**: the user drops downloads into `lit-review/pdfs/inbox/` (any file name), or leaves them in Downloads with `--inbox ~/Downloads`. Run `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --inbox-only` yourself. Unmatched files in `inbox/` are listed - if a file clearly belongs to a record (check its first page), rename it to `<id>.pdf` in `lit-review/pdfs/`. Extra copies go to `inbox/already_have/`.

## 4. Hand-off

Report in the standard format: PDFs available out of the shortlist, still missing (with the reason, e.g. "subscription, not reachable off campus"), and that the appraise-evidence skill comes next (full-text relevance and claims), then summarise-articles.
