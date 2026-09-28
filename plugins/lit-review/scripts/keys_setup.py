#!/usr/bin/env python3
"""Choose, create or check the API key file this project uses (run by the user in Terminal).

The key file stays wherever you keep it; this project only remembers its path, in
lit-review/.keyfile (git-ignored). Key VALUES are never printed - only key names.

Usage (from the project root; K = python3 lit-review/scripts/keys_setup.py):
    K find                      search your computer for existing key/.env files
    K use 2                     use candidate number 2 from the last `find`
    K use "/path/to/keys.env"   use a key file you already have
    K new "/path/to/keys.env"   create a key file with an empty line for each key and open it
                                in your text editor to fill in (keys you leave empty are skipped)
    K new "/path/to/keys.env" --ask   same, but type the values in Terminal (hidden input)
    K new "/path/to/keys.env" --from "/path/to/old/.env"   copy all keys from an old file
                                (add --template to also add empty lines for missing keys)
    K show                      which key file this project uses and which key names it has

`find` starts from your home folder (and, on macOS, the cloud-storage folder inside
~/Library) because that is where key files usually are; use --roots to search other
folders instead. It writes lit-review/keyfile_candidates.txt (paths and key NAMES only)
so Claude can show you the options. Good places for a key file are outside cloud-synced folders
(OneDrive, Dropbox, iCloud Drive) and outside git repositories.
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import stat
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_DIR = HERE.parent                       # lit-review/
POINTER = PROJECT_DIR / ".keyfile"
CANDIDATES = PROJECT_DIR / "keyfile_candidates.txt"

KNOWN = [
    ("EMAIL", "contact email (PubMed, CrossRef, OpenAlex, Unpaywall)"),
    ("NCBI_API_KEY", "PubMed / NCBI"),
    ("ELSEVIER_API_KEY", "Scopus / Elsevier"),
    ("ELSEVIER_INSTTOKEN", "Elsevier institutional token (optional)"),
    ("WOS_API_KEY", "Web of Science Starter"),
    ("IEEE_API_KEY", "IEEE Xplore"),
    ("OPENALEX_API_KEY", "OpenAlex (optional)"),
    ("ZOTERO_API_KEY", "Zotero Web API"),
    ("ZOTERO_USER_ID", "Zotero user ID (a number)"),
    ("ZOTERO_GROUP_ID", "Zotero group ID (optional)"),
]
SYNCED = ("CloudStorage", "OneDrive", "Dropbox", "Mobile Documents", "Google Drive", "iCloud")
SKIP_DIRS = {".git", "node_modules", ".Trash", "__pycache__", "site-packages", ".venv", "venv",
             "env", "envs", "pkgs", ".cache", ".npm", ".conda", "miniconda3", "anaconda3",
             "Applications", ".local", ".cargo", ".rustup", "go"}
NAME_RX = re.compile(r"^(\.env(\..+)?|.+\.env|\.?research_apis.*|.*api[_-]?keys?.*\.(env|txt))$", re.I)
KEY_RX = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


def key_names(path: Path) -> list[str]:
    names = []
    try:
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            m = KEY_RX.match(line)
            if m and m.group(2).strip().strip("\"'"):
                names.append(m.group(1))
    except OSError:
        pass
    return names


def warnings_for(path: Path) -> list[str]:
    w = []
    s = str(path)
    if any(x in s for x in SYNCED):
        w.append("in a cloud-synced folder")
    for d in [path.parent, *path.parents]:
        if (d / ".git").exists():
            w.append("inside a git repository")
            break
    try:
        if os.name != "nt" and path.stat().st_mode & (stat.S_IRGRP | stat.S_IROTH):
            w.append("readable by other users (will be fixed with chmod 600)")
    except OSError:
        pass
    return w


def set_pointer(path: Path) -> None:
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    POINTER.write_text(str(path) + "\n", encoding="utf-8")
    gi = PROJECT_DIR / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    for entry in (".keyfile", "keyfile_candidates.txt"):
        if entry not in lines:
            lines.append(entry)
    gi.write_text("\n".join(lines) + "\n", encoding="utf-8")


def secure(path: Path) -> None:
    if os.name != "nt":
        path.chmod(0o600)


def report(path: Path) -> None:
    names = key_names(path)
    print(f"This project now uses: {path}")
    print(f"Keys found ({len(names)}): {', '.join(names) or '-'}")
    missing = [k for k, _ in KNOWN if k not in names]
    if missing:
        print(f"lit-review keys not set (only needed for the matching services): {', '.join(missing)}")
    for w in warnings_for(path):
        print(f"Note: the file is {w}.")
    print("Check the connections with:  python3 lit-review/scripts/check_keys.py --ping")


def _scan(root: Path, max_depth: int, deadline: float, found: list[Path], skip_library: bool) -> bool:
    """Walk root collecting key-file candidates. Returns False if the time limit was hit."""
    for dirpath, dirs, files in os.walk(root):
        d = Path(dirpath)
        depth = len(d.relative_to(root).parts)
        dirs[:] = [] if depth >= max_depth else [
            x for x in dirs
            if x not in SKIP_DIRS and not (x.startswith(".") and x != ".config")
            and not (skip_library and d == root and x == "Library")]
        for f in files:
            if NAME_RX.match(f) and not f.lower().endswith((".example", ".sample", ".template")):
                p = d / f
                try:
                    if p.is_file() and p.stat().st_size < 200_000 and key_names(p):
                        found.append(p)
                except OSError:
                    pass
        if time.time() > deadline:
            return False
    return True


def cmd_find(a) -> None:
    home = Path.home()
    deadline = time.time() + a.timeout
    found: list[Path] = []
    if a.roots:
        jobs = [(Path(r).expanduser(), a.depth, False) for r in a.roots]
    else:  # home folder (without ~/Library), plus cloud folders, which live in ~/Library/CloudStorage
        jobs = [(home, a.depth, True)]
        if (home / "Library" / "CloudStorage").is_dir():
            jobs.append((home / "Library" / "CloudStorage", a.depth + 2, False))
    complete = all(_scan(r, dpt, deadline, found, skip) for r, dpt, skip in jobs)
    if not complete:
        print(f"(search stopped after {a.timeout}s - results may be incomplete; narrow it with --roots)")
    found = sorted(set(found), key=lambda p: (-len(key_names(p)), str(p)))
    lines = []
    for i, p in enumerate(found, 1):
        w = warnings_for(p)
        lines.append(f"{i}. {p}\n   keys: {', '.join(key_names(p))}" + (f"\n   note: {'; '.join(w)}" if w else ""))
    out = "\n".join(lines) if lines else "No key files found."
    print(out)
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    CANDIDATES.write_text(out + "\n", encoding="utf-8")
    print(f"\n{len(found)} candidate(s); list saved to {CANDIDATES} (names only, no values).")
    print('Next: python3 lit-review/scripts/keys_setup.py use <number>   '
          '(or: new "<path>" --from <number>)')


def candidate(n: str) -> Path:
    if not CANDIDATES.exists():
        sys.exit("Run `find` first.")
    for line in CANDIDATES.read_text(encoding="utf-8").splitlines():
        m = re.match(rf"^{re.escape(n)}\. (.+)$", line)
        if m:
            return Path(m.group(1))
    sys.exit(f"No candidate number {n} in {CANDIDATES}.")


def cmd_use(a) -> None:
    path = candidate(a.path) if a.path.isdigit() else Path(a.path).expanduser()
    if not path.is_file():
        sys.exit(f"No file at {path}")
    secure(path)
    set_pointer(path.resolve())
    report(path.resolve())


def cmd_new(a) -> None:
    path = Path(a.path).expanduser()
    src = (candidate(a.src) if a.src and a.src.isdigit() else Path(a.src).expanduser()) if a.src else None
    existing: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = KEY_RX.match(line)
            if m and m.group(2).strip():
                existing[m.group(1)] = m.group(2).strip()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else [
        "# API keys. Never commit or share this file. Format: KEY=value (no quotes needed).",
        "# Empty entries are ignored - fill in only the keys you have.", ""]
    added: list[str] = []

    def add(k: str, v: str) -> None:
        nonlocal lines
        if k in existing or not v:
            return
        for i, line in enumerate(lines):  # fill an empty "KEY=" line in place
            if line.strip() == f"{k}=":
                lines[i] = f"{k}={v}"
                break
        else:
            lines.append(f"{k}={v}")
        existing[k] = v
        added.append(k)

    if src:
        if not src.is_file():
            sys.exit(f"No file at {src}")
        for line in src.read_text(encoding="utf-8-sig").splitlines():
            m = KEY_RX.match(line.rstrip("\r"))
            if not m:
                continue
            k, v = m.group(1), m.group(2).strip()
            if not (v[:1] in "\"'" and v[-1:] == v[:1]):
                v = re.split(r"\s+#", v, maxsplit=1)[0].strip()
            add(k, v)
    blanks: list[str] = []
    if a.src and not (a.template or a.ask):
        pass  # plain copy from an existing file
    elif not a.ask:
        # template mode: an empty line for each lit-review key not yet present
        present = set(existing) | {m.group(1) for m in (KEY_RX.match(x) for x in lines) if m}
        todo = [(k, d) for k, d in KNOWN if k not in present]
        blanks += [k for k, _ in KNOWN if k in present and k not in existing]  # empty lines from before
        if todo:
            lines += ["", "# lit-review keys (see the plugin's getting-keys guide for where to get them)"]
            for k, d in todo:
                lines += [f"# {d}", f"{k}="]
                blanks.append(k)
    elif sys.stdin.isatty():
        todo = [(k, d) for k, d in KNOWN if k not in existing]
        if todo:
            print("Type each value and press Enter (input is hidden). Press Enter alone to skip.")
        for k, d in todo:
            v = getpass.getpass(f"  {k} - {d}: ").strip() if k != "EMAIL" else input(f"  {k} - {d}: ").strip()
            add(k, v)
        while True:
            extra = input("Any other key to add? Type its NAME (or Enter to finish): ").strip()
            if not extra:
                break
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", extra):
                print("  names use letters, digits and _ only")
                continue
            add(extra, getpass.getpass(f"  {extra}: ").strip())
    path.parent.mkdir(parents=True, exist_ok=True)
    old_umask = os.umask(0o177)
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    finally:
        os.umask(old_umask)
    secure(path)
    print(f"Saved {path} (permissions 600) - added: {', '.join(added) or 'nothing new'}")
    set_pointer(path.resolve())
    report(path.resolve())
    if blanks:
        print(f"\nEmpty entries to fill in: {', '.join(blanks)}")
        if a.no_open:
            print(f'Open it with:  open -e "{path}"   (Mac)')
        else:
            opener = {"darwin": ["open", "-e"], "win32": ["notepad"]}.get(sys.platform, ["xdg-open"])
            try:
                import subprocess
                subprocess.Popen([*opener, str(path)])
                print("Opened it in your text editor - fill in the values you have, save, and close.")
            except OSError:
                print(f"Open {path} in a text editor to fill in the values.")


def cmd_show(a) -> None:
    if os.environ.get("RESEARCH_APIS_ENV"):
        print(f"RESEARCH_APIS_ENV overrides the project setting: {os.environ['RESEARCH_APIS_ENV']}")
    if not POINTER.exists():
        print("No key file set up for this project yet. Run `find`, `use` or `new` (see --help).")
        return
    path = Path(POINTER.read_text(encoding="utf-8").strip()).expanduser()
    if not path.is_file():
        print(f"This project points to {path}, but that file does not exist.")
        return
    report(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find", help="search for existing key files")
    f.add_argument("--roots", nargs="*",
                   help="folders to search instead of the default starting points (home folder + cloud storage)")
    f.add_argument("--depth", type=int, default=7)
    f.add_argument("--timeout", type=int, default=90)
    u = sub.add_parser("use", help="use an existing key file (path or candidate number)")
    u.add_argument("path")
    n = sub.add_parser("new", help="create (or top up) a key file")
    n.add_argument("path")
    n.add_argument("--from", dest="src", help="copy keys from this file (path or candidate number)")
    n.add_argument("--template", action="store_true",
                   help="with --from: also add empty lines for missing lit-review keys and open the file")
    n.add_argument("--ask", action="store_true", help="type missing values in Terminal (hidden) instead of editing")
    n.add_argument("--no-open", action="store_true", help="do not open the file in a text editor")
    sub.add_parser("show", help="show the key file this project uses")
    a = ap.parse_args()
    {"find": cmd_find, "use": cmd_use, "new": cmd_new, "show": cmd_show}[a.cmd](a)


if __name__ == "__main__":
    main()
