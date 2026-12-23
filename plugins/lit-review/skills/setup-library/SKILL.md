---
name: setup-library
description: Records where a lit-review project's papers live - which reference manager (Zotero, EndNote, Mendeley or plain PDF folders), stored or linked files, the linked-files folder and file-naming scheme, the Zotero collection and the library proxy - so PDFs are found in the user's library, new ones are saved the way the user already works, and nothing is duplicated inside the project. Use when starting a lit-review project, before retrieving PDFs when lit-review/library.json does not exist, or when the user says "use my Zotero", "my PDFs are in ...", "I use EndNote / Mendeley", "save the PDFs into my library", "linked files", or "change where PDFs go".
---

# Set up the project's reference library

Settings live in `lit-review/library.json` (git-ignored; folder paths and preferences, no keys), written with `lit-review/scripts/library_setup.py` (if the scripts are missing or outdated, copy them as described in the setup-keys skill, "Scripts in the project"). `python3 lit-review/scripts/library_setup.py fields` lists every setting.

Rules:

- Assume nothing about the user's computer. Every folder comes from Zotero's own settings (`detect`) or from the user, and is stored per project. Never write a folder path into a script, a skill file or the key file.
- `detect` only reads files. Use the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands) and run it yourself if the session can access local Zotero settings.
- Claude may read `lit-review/library_detected.txt` and `lit-review/library.json`.

## 1. How does the user manage references?

Ask once (AskUserQuestion when available). Put the likely answer first, marked recommended: Zotero if the key file has Zotero keys (from `check_keys.py` output) or the user mentioned Zotero.

- **Zotero**
- **EndNote or Mendeley**
- **Only PDF folders** (no reference manager)
- **None - keep PDFs in the project** (`lit-review/pdfs/`, with the inbox for manual downloads)

## 2. Zotero: read its settings

Run `python3 lit-review/scripts/library_setup.py detect` in the selected mode, then read `lit-review/library_detected.txt`. Draft the settings from it and show them as one block ("change anything that is wrong - otherwise I'll use this"):

- `files`: `linked` if a linked-files base folder is set, or if a file plugin (ZotMoov, Attanger, ZotFile) moves attachments into a folder. Otherwise `stored`.
- `linked_dir`: the linked-files base folder (or the plugin's destination folder). `storage_dir`: `<data directory>/storage`.
- `naming`: Zotero's rename template (the Zotero default if none is set). If a file plugin renames with its own pattern, translate it to a Zotero template when that is unambiguous, otherwise ask. The script supports firstCreator, authors, year, title, shortTitle, publicationTitle and DOI, with prefix, suffix, truncate, case, max and join, and no `{{ if }}` blocks. It stops with an error on anything else rather than guessing.
- `save_subfolder`: a fixed subfolder if the plugin files new papers into one. Subfolder patterns with variables are not supported - leave it empty and say so.
- `zotero_access`: how the scripts look items up:
  - `local-api` if the local API is enabled. This needs Zotero running, and in Zotero 7 the setting "Allow other applications on this computer to communicate with Zotero" under Settings > Advanced.
  - `web-api` if the key file has `ZOTERO_API_KEY` and `ZOTERO_USER_ID`/`ZOTERO_GROUP_ID`.
  - `none` otherwise. Items are then matched only by the file names in the folders, and the import file cannot skip items that are already in the library.
- Choosing Zotero sets both the first place to look for PDFs and the destination for newly retrieved PDFs. Record the intended `collection` (propose "Lit review - <short project title>") and use it to verify the filing destination.
- `save_into_library`:
  - Recommend `true` for linked setups and keep it `false` for stored setups. This setting controls file placement. A PDF is filed in Zotero once it is attached to the matching item.
  - Stage new PDFs that need importing in `lit-review/pdfs/` so Zotero can file them using its own storage and naming settings. Follow [the Zotero handoff](../retrieve-pdfs/SKILL.md#2-get-the-new-items-into-zotero) for both storage modes.

After recording (step 5), `show` prints an example file name for `naming`: compare it with a few real file names in the user's folder and correct it with `set` if it differs.

## 3. EndNote, Mendeley or plain folders

Ask for the folder(s) that hold the PDFs and record them as `pdf_folders`. For EndNote this is usually the library's `.Data/PDF` folder. For Mendeley it is the folder the user has set it to organise or watch. Papers there are matched by file name, and with `--deep-scan` also by the DOI or title on the first pages. New PDFs go to `lit-review/pdfs/`, and the user adds them to their manager themselves.

## 4. Proxy and browser (optional)

- `proxy_prefix`: the library proxy prefix that links are routed through so the login happens once (e.g. an EZproxy `https://<proxy host>/login?url=`). Ask for it - it is on the library's website, often as a bookmarklet. Never guess one.
- `browser`: the browser `open_papers.py` uses (macOS app name; default Google Chrome, where the Zotero Connector and library login usually are).

## 5. Record

Run it yourself (offline, it only writes the project file), quoting paths with spaces:

`python3 lit-review/scripts/library_setup.py set manager=zotero files=linked linked_dir="<folder>" storage_dir="<folder>" naming='<template>' zotero_access=local-api collection="<name>" save_into_library=true`

Then `library_setup.py show`. "NOT FOUND" next to a folder is expected when Claude's environment cannot see the user's folders (e.g. Cowork before folder access is granted). It matters only when the user runs it themselves.

## 6. Folder access

With a library, PDFs are never copied into the project; Claude reads them where they are for appraisal and summaries. When the library folder is not visible in this session:

- request access to the linked-files folder (and the storage folder for stored files) with the folder-access tool, when one is available (e.g. `request_directory`), and say why in one sentence: "to read the papers for the summaries without copying them into the project".
- Note where it is mounted, and pass that location as `--root linked=<mounted path>` (or `storage=`, `folder1=`) to `pdf_to_text.py` and `fetch_pdfs.py --offline`.
- Linked files that sit outside `linked_dir` are recorded with their full path and cannot be remapped with `--root`; if some are reported as not reachable, ask the user to connect that folder too or add it to `pdf_folders`.
- Write access is not needed. `fetch_pdfs.py` needs write access in whichever environment saves PDFs into the library folder.

Report in the standard format (manage-volume `references/status-report.md`), e.g. "**Library: Zotero, linked files in <folder>, new PDFs named like 'Smith et al. - 2023 - Vibration for pain relief'**".
