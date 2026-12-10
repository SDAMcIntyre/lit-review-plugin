---
name: setup-keys
description: Sets up which API key file a lit-review project uses (PubMed/NCBI, Scopus/Elsevier, Web of Science, IEEE, Zotero, email for Unpaywall/OpenAlex) - finding the user's existing key or .env files, pointing the project at one, or creating a new one with values typed in privately - and checks the connections. Use when starting a lit-review project, when the user says "set up my API keys", "use my existing .env", "add my Scopus key", "which keys do I have", "check my literature API access", or when a lit-review command reports a missing key or no key file.
---

# Set up the project's API keys

Each project records which key file it uses: `lit-review/.keyfile` holds the file's path (git-ignored). The key file itself stays wherever the user keeps it - often one central file shared by all their projects - and is never copied into the project. The plugin assumes no fixed location. Only the lit-review scripts read the key file.

## Rules

- Never open, read, print or copy the key file, or any `.env` file. Claude may read `lit-review/.keyfile` (a path) and `lit-review/keyfile_candidates.txt` (paths and key NAMES only). To learn which keys exist, use `keys_setup.py show` or `check_keys.py` output.
- Never ask for access to the folder containing a key file.
- Never ask the user to type or paste a key into the chat - values are entered only in Terminal (`keys_setup.py new` hides the input). If a key is pasted anyway, do not repeat it; tell the user to put it in the key file and suggest rotating it.

## Python environment

After copying the project scripts and before the first Python command, check whether Conda is available. If it is installed but absent from the shell path, use its known executable path when available. Run `conda env list --json` and inspect the environment paths for an environment named `lit-review`.

- If the environment exists, verify it with `conda run -n lit-review python -m pip check` and use it for the review scripts.
- If Conda is available and the environment is missing, create it from the review project with `conda env create -f lit-review/scripts/environment.yml`, then run the same check. In a code session, run these steps yourself. In a session without shell access, offer a code session or provide the setup commands as a complete block.
- If Conda is unavailable, use an existing Python 3.9+ environment with the packages in `lit-review/scripts/requirements.txt`, or install those packages into an isolated environment. If creation or verification fails, report the reason and resolve it before proceeding.

Older project copies may have the current scripts version but lack `environment.yml`. Copy the packaged file alongside `requirements.txt` if it is missing, without replacing existing files. When the workflow resumes or starts directly at a later step, perform the environment check if it has not yet been done in this session.

## Workflow

Use the [command execution check](../run-search/SKILL.md#choose-how-to-run-commands). In a code session, run discovery, selection and connection checks yourself. Leave entering new values to the user, using their editor or terminal prompt.

1. Make sure the project has the scripts (see "Scripts in the project" below).
2. If `lit-review/.keyfile` exists, the project is already set up: go to step 5.
3. Offer the three routes in one question (AskUserQuestion when available), with the first as the recommendation:
   - **Search for existing key files (Recommended)** - `python3 lit-review/scripts/keys_setup.py find`. It starts from the home folder and the cloud-storage folders (say so; `--roots <folders>` searches elsewhere instead) and looks for `.env`-style files and writes `lit-review/keyfile_candidates.txt` with each file's path, its key names and warnings (cloud-synced, inside a git repo). Read that file and present the candidates briefly. Recommend the one with the most relevant keys that is outside synced folders and repositories.
   - **Use a file at a known path** - the user gives the path.
   - **Create a new key file** - the user types values in Terminal, hidden.
4. Apply the choice:
   - Good candidate or known path: `python3 lit-review/scripts/keys_setup.py use <number or "path">`.
   - The best candidate sits in a cloud-synced folder or a git repository (e.g. a project `.env` in OneDrive): recommend creating a central file from it instead, somewhere outside synced folders and repositories, and let the user choose the location (e.g. a file in their home folder). `python3 lit-review/scripts/keys_setup.py new "<new path>" --from <number or "path">` copies all its keys (nothing else is added or opened).
   - Option 3, new file from scratch: `python3 lit-review/scripts/keys_setup.py new "<path>"`. It creates the file with an empty `KEY=` line (and a one-line description) for each lit-review key and opens it in the user's text editor; they fill in the values they have, save and close. Empty entries are ignored. If they prefer typing values into Terminal (hidden), add `--ask`.
   Each of these records the path in `lit-review/.keyfile`, sets permissions to 600, and prints the key names found.
5. Check: `python3 lit-review/scripts/check_keys.py --ping` - key names and HTTP status per service, never values. Mention only missing keys that this project needs (e.g. Zotero keys when the user wants Zotero PDFs), point to `references/getting-keys.md` for how to get them, and tell the user to add them by editing the key file in a text editor (or run `keys_setup.py new "<same path>"`, which adds empty lines only for the missing lit-review keys and opens the file).

The same key file can serve every project: in the next project, `find` lists it, and `use` points that project at it.

Next, record where the user's papers live (reference manager, library folders) with the setup-library skill. Folder locations never go into the key file.

Report in the standard format (manage-volume `references/status-report.md`).

## Interpreting --ping

- `HTTP 200` - working.
- `HTTP 401/403` - key wrong, expired or not entitled. Scopus and WoS keys are often tied to the institution's network: retry on campus or VPN.
- `FAILED ... ConnectionError` - no network route to that service from the user's computer (VPN, firewall, proxy).

## Scripts in the project

The scripts ship in the plugin's `scripts/` folder: `${CLAUDE_PLUGIN_ROOT}/scripts/`, i.e. two levels above this SKILL.md (`<this skill's base directory>/../../scripts/`) if the variable is not expanded. Users cannot easily find that folder, so copy all its files into the project as `lit-review/scripts/` (read each file there and write it into the project folder). If `lit-review/scripts/VERSION` exists and matches the plugin's `scripts/VERSION`, skip the copy; if it is older, overwrite the script files and tell the user ("updated the project scripts from 0.7.2 to 0.7.4"). Do this check whenever a skill is about to hand over or run a script, not only at setup: a project copy left behind keeps old bugs. If the project copy is *newer* than the plugin's, the installed plugin is out of date: do not overwrite, and tell the user to update the plugin (in the desktop app, from the plugin's marketplace). The user needs Python 3 with the packages in `requirements.txt` (`python3 -m pip install -r lit-review/scripts/requirements.txt`, inside their conda/venv environment if they use one). On macOS the system `python3` (`/usr/bin/python3`) usually lacks them while the user's Terminal uses conda's: the scripts then stop with a message naming the Python they ran under. When you write commands for the user, use plain `python3` and, if they use conda, remind them to run them in the Terminal where conda is active (or give the full path, e.g. `~/miniconda3/bin/python3`). The commands are written for macOS/Linux; on Windows use `py -3` instead of `python3`.
