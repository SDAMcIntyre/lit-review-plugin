# lit-review

A reusable literature-review workflow for any project. Claude does the thinking
(query design, screening, appraisal, summarising) in the conversation; small scripts do
the API calls. No Anthropic API key or API billing is needed.

## Skills

| Skill | What it does |
|---|---|
| literature-review | Start here: triggers on plain requests to search the literature on a topic, checks the project's state, recommends full review vs quick scan, and hands over to the next step |
| setup-keys | Points the project at your API key file (find / use / create) and tests each API |
| setup-library | Records where your papers live: Zotero (stored or linked files, naming scheme, collection), EndNote/Mendeley/PDF folders, library proxy |
| formulate-queries | Research question -> concepts -> database-specific queries (`queries.json`) + `protocol.md` |
| run-search | Hit counts, downloads results, merges + de-duplicates into `corpus.csv`, fills abstracts |
| manage-volume | No limits asked up front: at each stage shows the real count, effort, a category breakdown with examples and a recommendation; applies the reduction chosen. Also holds the standard status-report format |
| rank-relevance | Pre-filter, title pre-screen and abstract scoring in keyword-priority order, with stopping rule, subagents and blind QC; capped shortlist |
| chase-citations | Backward and forward citation chasing from the shortlist via OpenAlex (forward filtered by the project's topic terms); new records merge into the corpus for screening |
| retrieve-pdfs | Your library -> Unpaywall/OpenAlex/Europe PMC -> Elsevier (entitled) -> your browser with the Zotero Connector -> checklist; new PDFs saved into your library folder with your naming scheme, plus a Zotero import file |
| appraise-evidence | Full-text relevance re-score, claims, paper-to-claim links with contribution and relative strength, combined strength per claim (triangulation) |
| summarise-articles | Bottom-line-first summaries separating data, authors' conclusions and Claude's assessment; shared glossary; evidence table and combined file grouped by claim |

## Keys and library settings

Each project records which key file it uses (`lit-review/.keyfile`, git-ignored); the key
file stays wherever you keep it, and one file can serve all your projects. Set it up with
`python3 lit-review/scripts/keys_setup.py`:

- `find` - search for existing key/.env files, starting from your home folder and cloud
  folders (`--roots` for others; lists paths and key names only)
- `use <number or path>` - point this project at one of them
- `new "<path>" --from <number or path>` - create a key file by copying all keys from an old one
- `new "<path>"` - create a key file with empty lines for the lit-review keys, opened in your
  text editor to fill in (`--ask` to type the values in Terminal instead)

Then run `python3 lit-review/scripts/check_keys.py --ping`. Only the scripts read the key file and their output omits key values. See skills/setup-keys/references/getting-keys.md.

Where your papers live is a separate, per-project setting (`lit-review/library.json`,
git-ignored): `library_setup.py detect` reads Zotero's own settings, `set` records what you
confirm. No folder on your computer is hard-coded anywhere.

## Who runs what

With access to the project and any required services, the plugin runs the commands in the code session. Otherwise it can suggest a code session or give a complete block for your Terminal.

| Commands that may need keys, network or local services | Offline commands |
|---|---|
| keys_setup.py, check_keys.py, library_setup.py detect | library_setup.py set / show |
| lit_search.py (counts, samples, downloads) | build_corpus.py without --enrich, prefilter.py, categorise.py |
| build_corpus.py --enrich | rank_helper.py (screening, full-text scores), claims.py |
| fetch_pdfs.py, open_papers.py, citation_chase.py | pdf_to_text.py, compile_summaries.py, fetch_pdfs.py --offline / --inbox-only / --mark-imported |

Claude copies the scripts into each project as `lit-review/scripts/` so the commands are
short and the exact versions used are kept with the project.

Key-file variables: EMAIL, NCBI_API_KEY, ELSEVIER_API_KEY, ELSEVIER_INSTTOKEN, WOS_API_KEY,
IEEE_API_KEY, OPENALEX_API_KEY, ZOTERO_API_KEY, ZOTERO_USER_ID, ZOTERO_GROUP_ID.

## Project layout created by the skills

```
lit-review/
  .keyfile  library.json  protocol.md  queries.json  corpus.csv  shortlist.csv
  zotero_import.ris  claims.json  claim_links.csv  claims_table.md  glossary.md  evidence_table.csv
  exports/  manual/  rank_batches/  text/  summaries/ (INDEX.md, ALL.md)
  pdfs/  (pdf_status.csv, missing_pdfs.md; PDFs here only without a library)
```

## Requirements

Python 3.9+, `python3 -m pip install -r lit-review/scripts/requirements.txt` (requests,
pypdf; pdfplumber and bibtexparser optional). `pdftotext` (poppler) is used when installed.
Commands are written for macOS/Linux; on Windows use `py -3` and Git Bash.
Network access to the API domains listed in getting-keys.md.
