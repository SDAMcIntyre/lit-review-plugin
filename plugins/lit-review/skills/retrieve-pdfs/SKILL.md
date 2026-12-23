---
name: retrieve-pdfs
description: Gets full-text PDFs for shortlisted papers the way the user already works - first from their reference library (Zotero, or EndNote/Mendeley/PDF folders), then legal open-access copies (Unpaywall, OpenAlex, Europe PMC), subscription full text via the Elsevier API when entitled, then the user's own browser (Claude in Chrome saving to Downloads, which the script then files; the Zotero Connector only as a last resort), and finally a checklist - saving new PDFs into the user's library with their naming scheme and pushing new items into Zotero without an import dialog. Use when the user says "get the PDFs", "download the full texts", "find the papers in my Zotero", "which PDFs are missing", "add them to Zotero", or "I've saved the PDFs".
---

# Retrieve full-text PDFs

Inputs: `lit-review/shortlist.csv` (from rank-relevance) or any CSV with `id`, `title`, `doi`, `pmid`, plus `lit-review/library.json`. Outputs in `lit-review/pdfs/`:

- `pdf_status.csv` - per record: status (found / missing / retry = a network or server error, asked again next run / abstract-only = a conference abstract, not looked for), source, `root` + `path` (where the PDF is), `in_library`: yes / import / attach / unattached (a PDF in Zotero not attached to its item) / "yes (no PDF)" / no / n/a, and `asked`: the online sources that already answered for this paper.
- `missing_pdfs.md` and sometimes `attach_to_zotero.md`.
- `lit-review/zotero_import.ris`.

Scripts: the project copy in `lit-review/scripts/` (if missing or outdated, copy it as described in the setup-keys skill, "Scripts in the project"). `fetch_pdfs.py` prints its version on the first line - if a run shows an older one, update the project copy first.

**Library first.** If `lit-review/library.json` does not exist, run the setup-library skill before anything else. With a library, PDFs are kept once, in the library: the project records only where each one is, and no copies are made in `lit-review/pdfs/`. Without a library (`manager: none`), PDFs go to `lit-review/pdfs/<id>.pdf`.

Use the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands) for PDF retrieval, including commands that need network, local library or browser access. For offline retrieval, use the mounted library path if needed (`--root linked=<mounted path>`). Automatic retrieval can run [at the same time as citation chasing](../run-search/SKILL.md#steps-that-can-run-at-the-same-time).

Only legal routes: the user's library, open access, the user's institutional subscriptions, or the user downloading themselves. Never use shadow libraries (Sci-Hub, LibGen, Anna's Archive etc.), never bypass paywalls, and never bulk-crawl publisher sites - the scripts do not download from publisher pages.

Before starting, tell the user the shortlist size. If it passes the shortlist check-in point and has not been reviewed yet, offer the category view first (manage-volume skill, option H) - every paper kept here means a PDF to find and a summary to read.

## 1. Automatic retrieval

Run in the selected mode: `python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs`

Suggest running it on the campus network or VPN so subscription content (Elsevier) is reachable. With `zotero_access: local-api`, Zotero must be running; if Zotero cannot be read the script stops rather than risk duplicate imports. Every run re-checks Zotero and the library folders for all missing papers, and re-checks items offered for import earlier. Each online source (Unpaywall, OpenAlex, Europe PMC, Elsevier) is asked once per paper and recorded in `asked`, so a library-only run (`--sources zotero library`) does not block the online lookups of a later full run. `--retry-missing` re-asks sources that already said "not here" (e.g. Elsevier after connecting the VPN).

The script stops with a clear message if the Python it runs under lacks `requests` (common on macOS: the system `python3` vs the user's conda one) - then give the command with the right interpreter (setup-keys skill, "Scripts in the project").

Per record, in this order, stopping at the first real PDF:

1. **Zotero** - items matched by DOI, then exact title, through the Web API or the local API. Every matching item is checked, so a PDF under one of several duplicate items is found; the run lists papers with duplicate items (Zotero Connector saves often make them) for the user to merge under Duplicate Items. Linked files (also `attachments:` paths relative to the base folder) and stored files are used where they are. Stored files that exist only on zotero.org are downloaded (Web API). PDFs in Zotero that are not attached to any item (Connector saves from a PDF tab can produce these, named e.g. `main 2.pdf` or `pnas.pdf`) are matched by the DOI or title on their first page; they count as found, and `attach_to_zotero.md` tells the user to drag each onto its item (or Create Parent Item).
2. **Library folders** - PDFs in `linked_dir`, `storage_dir` and `pdf_folders`, matched by file name (title words plus year or first author; accents ignored, and a title cut short in the file name still matches). Add `--deep-scan` to also match by the DOI or title on the first pages. It is slow the first time on a large library and cached after that; offer it when Zotero is not reachable or for EndNote/Mendeley folders.
3. **Unpaywall** (needs `EMAIL`), 4. **OpenAlex**, 5. **Europe PMC** - open-access copies by DOI/PMID.
6. **Elsevier API** - ScienceDirect PDFs (DOI prefix 10.1016) for subscribed content, only from the campus network/VPN or with `ELSEVIER_INSTTOKEN`. A one-page preview is rejected as "not entitled". The API may still offer the full text as XML/plain text, but without figures - it is not used and never counted as a PDF. Articles before about 1995 return HTTP 400.

Records marked as conference/meeting abstracts at screening (`record_format` = abstract-only, rank-relevance skill) are not looked for; they are listed at the end of `missing_pdfs.md`. `--include-abstracts` looks for them anyway.

Downloaded files are checked to be real PDFs. With Zotero configured, a new PDF that needs importing stays in `lit-review/pdfs/<id>.pdf` as a staged file, including downloads from a browser or other fallback. Use the Zotero handoff below to file it. Options: `--sources zotero library` to restrict, `--retry-missing` to re-ask sources that already said no (e.g. after connecting the VPN), `--limit N` for a test run, `--root NAME=PATH` when a library folder is mounted elsewhere.

Other publisher APIs (IEEE, Wiley TDM, Springer Nature) give only open-access PDFs or need separate text-and-data-mining agreements; do not attempt them unless the user has such access set up.

After retrieval, read `lit-review/pdfs/pdf_status.csv` and continue to the Zotero handoff for pending PDFs when Zotero is configured. In the status report (manage-volume `references/status-report.md`), give separate counts for verified Zotero attachments, downloaded PDFs pending filing, and missing PDFs. Include any filing blocker and the next action.

## 2. Get the new items into Zotero

The filing step is complete for a PDF when a Zotero re-check finds a readable attachment on the matching item and confirms the item is in the intended collection, if configured. Match by DOI or exact title. `status=found` only establishes PDF availability. Found rows with `in_library=import`, `attach`, `unattached`, `no` or unknown membership still need reconciliation, including files staged by another retrieval method. Check Zotero for an existing item before creating one. Attach to the existing item when present.

Before importing, verify that the collection selected in Zotero matches `library.json`. Use the push or manual route below for the records in scope. For a PDF-only filing request, restrict the import input to records with PDFs. The push and ordinary RIS routes can also import metadata-only items, which belong in a separate import when requested. Re-check the attachments after filing. If the collection or attachments cannot be verified, keep the staged files, report how many remain pending and say what is needed to finish.

Do not use Zotero's Add Item by Identifier (the magic wand): its box is single-line, so a pasted list only takes the first DOI (seen twice). And do not point an import's `L1` link at a PDF that is already inside the linked-files folder: Zotero copies it again as a second, renamed file (seen with Zotero 7 and 10.0.4). So new downloads for papers Zotero does not have are always kept in `lit-review/pdfs/` (staged) until Zotero has imported them, even with `save_into_library` on; the next run finds Zotero's copy and deletes the staged one. If an earlier version saved files into the linked folder and Zotero then made its own copies, the run lists those leftover copies ("have a second copy made by Zotero") - tell the user to check and delete them; never delete them yourself.

Zotero's **Find Available PDF** found nothing for Elsevier (ScienceDirect) papers even on the campus network (2026-10-16; ScienceDirect's bot protection). For an Elsevier-heavy list, skip it and go straight to the browser route (section 3) with the ScienceDirect direct links.

**Push (Recommended).** Run `fetch_pdfs.py ... --push-zotero` in the selected mode (Zotero running, local API on). It imports every shortlisted paper Zotero does not have, with full metadata, into the collection **currently selected in Zotero** - no Import dialog (Zotero's local `/connector/import`). Tell the user to select the project collection in Zotero first; the script prints the selected collection and asks to confirm (`--yes` skips the question). With `--push-zotero`:

- New downloads are kept in `lit-review/pdfs/` (staged) and given to Zotero in the import; Zotero copies them into the library with its own file naming. The next run finds the items and deletes the staged copies.
- Papers with no PDF yet are imported as metadata-only items. Importing does **not** make Zotero look for PDFs (tested). Tell the user to select the new items in Zotero > right-click > **Find Available PDF**, then rerun the script. Items are never created twice: only papers Zotero was checked not to have are sent, and sent ids are kept in `pdfs/.zotero_pushed.json`.
- PDFs that were already saved into the linked folder by an earlier run are not linked in the import (it would duplicate them); they end up in `attach_to_zotero.md`.

**Manual import (without `--push-zotero`).** When `lit-review/zotero_import.ris` exists, it holds the papers Zotero does not have yet: those with a newly found PDF (linked to the staged copy in `lit-review/pdfs/`) and, when Zotero was checked, those still without a PDF as metadata-only items (authors written "Family, Given" so Zotero splits the names). Items already in Zotero are left out. **Send it to the user as a file card they can download and open** (e.g. SendUserFile, or the session's present-file tool) - never just name the path. Tell them in the same message:

- Zotero > File > Import... > pick the file.
- Tick "Place imported collections and items into new collection" and rename the new collection to `<collection from library.json>` afterwards.
- File handling: whichever option the dialog offers. The linked PDFs are staged copies outside the library, so Zotero copying them in (into storage, or into the linked folder by a linked-files setup) leaves exactly one copy in the library. Zotero 7's dialog did not offer "Link to files in original location" in a real run (2026-10-16) - do not promise it.
- Then select the new items without a PDF > right-click > **Find Available PDF** (except Elsevier papers, see above).

If the dialog differs from this, ask the user what they see. After the import:

- With `zotero_access` web-api or local-api, the next `fetch_pdfs.py` run finds the items itself.
- Otherwise run `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --mark-imported` yourself (offline) so they are not offered again.
- If the fetch output said Zotero was not checked, warn that the file may contain items the library already has. Zotero's duplicate merge (Duplicate Items) can clean them up.

`lit-review/pdfs/attach_to_zotero.md` lists new PDFs whose item was already in Zotero without a PDF, and PDFs in Zotero that are not attached to their item. Send it the same way: the user drags each file onto its item.

## 3. The rest: the user's browser

`missing_pdfs.md` has up to four parts. **"Free copy exists, but it needs a browser"** comes first: Unpaywall, OpenAlex or Europe PMC know an open-access copy (often PubMed Central), but the site answers a script with a check page instead of the PDF. These need no login and no Zotero Connector. **"Download by hand"**: sites whose bot protection blocks the Zotero Connector and scripts, so the user downloads the PDF in the browser (APS journals, journals.physiology.org, behind Cloudflare). Then the other missing papers, grouped by publisher so the user stays on one site and one login, with a per-publisher hint where needed (e.g. *Pain* on Wolters Kluwer: swap `/fulltext/` for `/pdf/` in the address). Last, the conference abstracts that were not looked for.

Prefer, in this order:

1. **Claude opens them in the user's Chrome** (any number up to ~20; check that the Claude in Chrome tools respond - list its tabs). Keep the user's own tabs out of it: ask them to open a new, empty Chrome window first (and close any earlier Claude tab group). Then call the tabs context tool with `createIfEmpty: true` - tested: the tab group is created in that new window, and tabs opened later stay there even when another window has focus. Close the tabs you opened when done. Open each free-copy link (the PMC article page, then its PDF link). Chrome saves a PDF to Downloads without asking unless the user has "Ask where to save each file before downloading" on - check this once. Then run in the selected mode `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --inbox ~/Downloads` (add `--push-zotero` if pushing). It reads the first page of PDFs changed in the last 3 days (`--inbox-days`), matches them by DOI or title, moves the matches into the library (or staging), and leaves every other file alone. Do not use the in-app browser for downloads: each download opens a "Save as" window the user must confirm, and it cannot be switched off.
2. **The user downloads them from the list** - the checkbox list in `missing_pdfs.md`, then `--inbox ~/Downloads`.
3. **Subscription papers**: `open_papers.py` (any number; `--tabs 5` opens five at a time, `--check-zotero` with the local API confirms each save) opens each paper at the publisher's direct PDF link when known, else its DOI, through `proxy_prefix`, for the user to save from their signed-in browser. Papers come grouped by publisher. When Claude starts it (no keyboard to press Enter), use `--batch N`: it opens the next N papers not opened before and exits; run it again for the next batch (`--reopen` starts over). `--ids` takes space- or comma-separated ids; in zsh pass a variable quoted (`--ids "$ids"`) - an unquoted `$ids` is not split there, and older versions then opened nothing.
4. **Last resort: the Zotero Connector** in the user's browser - saves the item and PDF, but often duplicates an item already in Zotero (merge under Duplicate Items). Use it only for papers the routes above cannot get. If a login is needed, the user signs in - never enter credentials. Stop and switch routes if a site blocks automation or shows a CAPTCHA.

Direct PDF links come from the publisher patterns in `scripts/_publishers.py`. Verified on real papers (2026-10-16): ScienceDirect (`/science/article/pii/<PII>/pdfft`; the PII comes from Crossref, looked up by `fetch_pdfs.py` and cached in `pdfs/.crossref_pii.json`), PNAS, Springer. Unverified: Taylor & Francis, SAGE, ACM. No direct link: Wiley (`/doi/pdfdirect/` failed), Oxford (one-time signed links), and journals that moved away from their DOI's publisher (*Pain* to Wolters Kluwer/Ovid, *Eur J Pain* to Wiley - both keep 10.1016 DOIs). If a link fails, rerun `open_papers.py` with `--doi-only` and tell the user so the pattern can be fixed.

When the user says they have saved papers, run in the selected mode `fetch_pdfs.py ... --sources zotero library --inbox ~/Downloads` (or run `--offline --inbox ~/Downloads` yourself when you can see both folders), then report.

**No library (`manager: none`)**: the user drops downloads into `lit-review/pdfs/inbox/` (any file name), or leaves them in Downloads with `--inbox ~/Downloads`. Run `fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --inbox-only` yourself. Unmatched files in `inbox/` are listed - if a file clearly belongs to a record (check its first page), rename it to `<id>.pdf` in `lit-review/pdfs/`. Extra copies go to `inbox/already_have/`.

## 4. Hand-off

Report in the standard format: PDFs available out of the shortlist, still missing (with the reason, e.g. "subscription, not reachable off campus"), and that the appraise-evidence skill comes next (full-text relevance and claims), then summarise-articles.
