# lit-review: a literature-review plugin for Claude and Codex

A set of skills and Python scripts for running a structured literature review with Claude or
Codex. The steps are: search strategy, database searches, screening, citation chasing, full-text
retrieval, appraisal and summaries. Counts and decisions are reported at each stage before the
next one starts.

Query design, screening, appraisal and summaries are done in the chat session. Database and API
calls are done by Python scripts. The plugin runs them in a code session with the necessary access or gives you commands for your Terminal. The plugin does not use the
Anthropic or OpenAI API, so it needs no API key or billing beyond a Claude or ChatGPT plan.

## What it does

| Stage | What happens | Skill |
|---|---|---|
| Start | Checks where the project is and recommends a **full review** (systematic database search) or a **quick scan** (10-20 key papers from a web search) | literature-review |
| Set up | Points the project at your API key file and records where your papers live (Zotero, EndNote, Mendeley or PDF folders) | setup-keys, setup-library |
| Search strategy | Turns your research question into concepts, synonyms and database-specific Boolean queries, saved with a search protocol | formulate-queries |
| Search | Gets hit counts and downloads results from PubMed, Scopus, Web of Science and IEEE Xplore, merges them with manual exports (e.g. ACM, CINAHL, PsycINFO), removes duplicates and fills in missing abstracts | run-search |
| Keep it manageable | At each stage shows the real count, the effort it means and a breakdown by category with example titles, then applies the reduction you choose | manage-volume |
| Screen | Rule-based pre-filter, title screen and abstract scoring against your question, with a stopping rule and blind quality checks; produces a ranked shortlist | rank-relevance |
| Citation chasing | Backward (shared references) and forward (newer citing papers) from the shortlist through OpenAlex | chase-citations |
| Full texts | Finds PDFs in your own library first, then legal open-access copies (Unpaywall, OpenAlex, Europe PMC), then subscription full text where you are entitled; saves new PDFs into your library with your naming scheme and gives you a Zotero import file | retrieve-pdfs |
| Appraise | Re-scores relevance on the full text, drafts the claims the evidence bears on, links each paper to claims (supports / contradicts / mixed) and rates the strength of evidence per claim | appraise-evidence |
| Summarise | Bottom-line-first summary of each paper, keeping what the data show apart from what the authors conclude and from the model's own assessment; evidence table and one combined file grouped by claim | summarise-articles |

Everything is written into a `lit-review/` folder in your project (protocol, queries, corpus,
screening decisions, claims, summaries), so the review can be continued across sessions,
checked, and reported.

See [`plugins/lit-review/README.md`](plugins/lit-review/README.md) for the full skill list,
how the plugin chooses where commands run, and the files each step creates.

## What you need

- **Claude** (desktop app or Claude Code) or **Codex** (ChatGPT desktop app or Codex CLI).
- **Python**: in a code session with Conda available, setup checks for the dedicated
  `lit-review` environment and creates it if missing. To create it manually from the repository root, use
  `conda env create -f plugins/lit-review/scripts/environment.yml`. Once the scripts are
  copied to a review project, the same specification is at `lit-review/scripts/environment.yml`.
  Run commands with `conda run -n lit-review python …`, or activate the environment first.
  For an existing Python 3.9+ environment, install the Python packages with
  `python3 -m pip install -r lit-review/scripts/requirements.txt`. The Conda environment also
  includes Poppler for PDF extraction.
- **An email address**, which is the only required setting. It lets you use PubMed, CrossRef,
  OpenAlex and Unpaywall politely.
- **Optional API keys** for more sources: Scopus/ScienceDirect (Elsevier), Web of Science
  Starter, IEEE Xplore, NCBI, OpenAlex and Zotero. Scopus, Web of Science and Elsevier full text
  usually also need your institution's network or VPN. See
  [getting-keys.md](plugins/lit-review/skills/setup-keys/references/getting-keys.md) for where
  each key comes from.
- **Optional reference manager**: Zotero (including linked-file libraries and the Zotero
  Connector), EndNote, Mendeley or plain PDF folders. Zotero has the most complete support.

macOS and Linux commands are given; on Windows use `py -3` and Git Bash.

## Install

**Claude Code:** this repository is a plugin marketplace.

```
/plugin marketplace add SDAMcIntyre/lit-review-plugin
/plugin install lit-review@research-tools
```

Update later with `/plugin marketplace update research-tools`.

**Claude desktop app:** clone this repository and build the plugin file:

```
./build.sh          # creates dist/lit-review.plugin
```

Then install `dist/lit-review.plugin` under *Customize -> Plugins -> Personal plugins*. Repeat
after each update.

**Codex (Codex CLI or ChatGPT desktop app):** the same repository is a Codex marketplace.

```
codex plugin marketplace add SDAMcIntyre/lit-review-plugin
codex plugin add lit-review@research-tools
```

Update later with `codex plugin marketplace upgrade research-tools`, then restart the app. If
you have the ChatGPT desktop app on a Mac but no `codex` command, the app includes one at
`/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex`.

Codex support is new: the plugin installs in Codex, but the workflow has been developed and
tested mainly in Claude.

## Getting started

Open your project folder in Claude or Codex and ask, for example:

> Search the literature on what functions have been proposed for affective touch.

The literature-review skill checks whether the project already has a review, recommends either
a full review or a quick scan, and goes through setup the first time (about 10 minutes for the
key file and library settings).

## Keys and data

- API keys are not stored in the plugin or in the project. Each project records only the path
  of a key file you choose. Only the scripts read key values. The session uses the scripts’ output, which omits key values.
- In your project, the setup scripts add a `lit-review/.gitignore` that keeps the key-file
  pointer and your library settings out of Git. Key files you create get owner-only permissions
  on macOS and Linux.
- New PDFs go into your own reference library, not into the plugin.

## Development

1. Change files under `plugins/lit-review/`.
2. Bump the version in `plugins/lit-review/.claude-plugin/plugin.json` (Claude),
   `plugins/lit-review/plugin.json` (Codex) and `plugins/lit-review/scripts/VERSION` (keep
   all three equal), and add an entry to [CHANGELOG.md](CHANGELOG.md).
3. Run `./build.sh`. It checks that the three versions and both manifests match, and builds the
   desktop-app package.
4. Commit and push. Claude Code and Codex users get the new version with the update commands
   above. Desktop-app users reinstall the built file.

Projects pick up new script versions automatically: the skills compare
`lit-review/scripts/VERSION` in the project with the plugin's and refreshes the project copy.

Known problems and fixed issues are tracked in [ISSUES.md](ISSUES.md).

## Licence

MIT. See [LICENSE](LICENSE).
