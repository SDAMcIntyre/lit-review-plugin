#!/usr/bin/env python3
"""Record where this project's reference library and PDFs are (lit-review/library.json).

Nothing about your library is assumed: `detect` reads Zotero's own settings to suggest
values, and `set` records what you confirm. library.json is git-ignored and holds folder
paths and preferences only - no keys.

Usage (from the project root; L = python3 lit-review/scripts/library_setup.py):
    L detect                        read Zotero's settings (data folder, linked-files base
                                    folder, file-naming template, ZotMoov/Attanger/ZotFile
                                    settings) -> lit-review/library_detected.txt
    L detect --prefs "/path/to/prefs.js"   use a specific Zotero profile
    L set manager=zotero files=linked linked_dir="/path/to/Papers" save_into_library=true
    L set pdf_folders="/path/one,/path/two"     (comma-separated list)
    L show                          current settings, and whether each folder exists here
    L fields                        what each setting means

`detect` looks for Zotero profiles in the standard places for your system
(macOS: ~/Library/Application Support/Zotero/Profiles, Windows: %APPDATA%/Zotero/Zotero/Profiles,
Linux: ~/.zotero/zotero). Use --prefs for any other location. It only reads files.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _library as L  # noqa: E402

DETECTED = L.LIT_DIR / "library_detected.txt"
PREF_RX = re.compile(r'^user_pref\("([^"]+)",\s*(.*)\);\s*$')
INTERESTING = ("extensions.zotero.dataDir", "extensions.zotero.useDataDir",
               "extensions.zotero.baseAttachmentPath", "extensions.zotero.saveRelativeAttachmentPath",
               "extensions.zotero.attachmentRenameTemplate", "extensions.zotero.attachmentRenameFormatString",
               "extensions.zotero.autoRenameFiles", "extensions.zotero.autoRenameFiles.linked",
               "extensions.zotero.httpServer.localAPI.enabled")
PLUGIN_PREFIXES = ("extensions.zotmoov.", "extensions.attanger.", "extensions.zotfile.")


def profile_prefs() -> list[Path]:
    home = Path.home()
    bases = [home / "Library" / "Application Support" / "Zotero" / "Profiles", home / ".zotero" / "zotero"]
    if os.environ.get("APPDATA"):
        bases.append(Path(os.environ["APPDATA"]) / "Zotero" / "Zotero" / "Profiles")
    return sorted(p for b in bases if b.is_dir() for p in b.glob("*/prefs.js"))


def read_prefs(path: Path) -> dict:
    prefs = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PREF_RX.match(line.strip())
        if m:
            try:
                prefs[m.group(1)] = json.loads(m.group(2))
            except json.JSONDecodeError:
                prefs[m.group(1)] = m.group(2)
    return prefs


def cmd_detect(a) -> None:
    files = [Path(a.prefs).expanduser()] if a.prefs else profile_prefs()
    if not files:
        sys.exit("No Zotero profile found in the standard places. If you use Zotero, pass the path of "
                 "its prefs.js with --prefs (it sits in a Profiles/<name>/ folder inside Zotero's "
                 "application-support folder, not in the Zotero data directory). Otherwise record "
                 "the library details with `set`.")
    lines = []
    for f in files:
        if not f.is_file():
            sys.exit(f"No file at {f}")
        p = read_prefs(f)
        data_dir = p.get("extensions.zotero.dataDir") if p.get("extensions.zotero.useDataDir") else None
        dd_note = "" if data_dir else "  (not set in prefs - Zotero's default)"
        data_dir = data_dir or str(Path.home() / "Zotero")
        storage = Path(data_dir) / "storage"
        template = (p.get("extensions.zotero.attachmentRenameTemplate")
                    or p.get("extensions.zotero.attachmentRenameFormatString"))
        lines += [f"Profile: {f}",
                  f"  data directory:        {data_dir}{dd_note}",
                  f"  storage folder:        {storage}  ({'exists' if storage.is_dir() else 'NOT FOUND'})",
                  f"  linked-files base dir: {p.get('extensions.zotero.baseAttachmentPath') or '(not set)'}",
                  f"  file-naming template:  {template or '(not set - Zotero default: ' + L.ZOTERO_DEFAULT_TEMPLATE + ')'}",
                  f"  rename linked files:   {p.get('extensions.zotero.autoRenameFiles.linked', '(default: no)')}",
                  f"  local API enabled:     {p.get('extensions.zotero.httpServer.localAPI.enabled', '(default: no)')}"]
        plugin = {k: v for k, v in p.items() if k.startswith(PLUGIN_PREFIXES)}
        if plugin:
            lines.append("  file-management plugin settings:")
            lines += [f"    {k} = {v}" for k, v in sorted(plugin.items())]
        else:
            lines.append("  file-management plugins (ZotMoov / Attanger / ZotFile): none found")
    out = "\n".join(lines)
    print(out)
    L.LIT_DIR.mkdir(parents=True, exist_ok=True)
    DETECTED.write_text(out + "\n", encoding="utf-8")
    print(f"\nSaved to {DETECTED}. Nothing was changed; record the settings with `set`.")


def parse_value(key: str, raw: str):
    kind = L.FIELDS[key][0]
    if kind == "bool":
        if raw.lower() not in ("true", "false", "yes", "no"):
            raise ValueError(f"{key} must be true or false")
        return raw.lower() in ("true", "yes")
    if kind == "list":
        return [x.strip() for x in raw.split(",") if x.strip()]
    return raw.strip()


def cmd_set(a) -> None:
    cfg = L.load()
    for pair in a.pairs:
        if "=" not in pair:
            sys.exit(f"Expected name=value (got {pair!r}). See `fields`.")
        k, v = pair.split("=", 1)
        k = k.strip()
        if k not in L.FIELDS:
            sys.exit(f"Unknown setting {k!r}. See `fields`.")
        cfg[k] = parse_value(k, v)
    try:
        L.save(cfg)
    except ValueError as e:
        sys.exit(f"Not saved: {e}")
    ensure_gitignore()
    cmd_show(a)


def ensure_gitignore() -> None:
    gi = L.LIT_DIR / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    for entry in ("library.json", "library_detected.txt", ".library_index.json"):
        if entry not in lines:
            lines.append(entry)
    gi.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_show(a) -> None:
    cfg = L.load()
    if not cfg["_configured"]:
        print("No library settings for this project yet (lit-review/library.json). Use `detect` and `set`.")
        return
    print(f"Library settings ({L.CONFIG}):")
    for k in L.FIELDS:
        v = cfg.get(k)
        note = ""
        if L.FIELDS[k][0] == "path" and v:
            note = "  (exists)" if Path(v).expanduser().is_dir() else "  (NOT FOUND on this computer)"
        if k == "pdf_folders" and v:
            v = "; ".join(f"{x}{'' if Path(x).expanduser().is_dir() else ' (NOT FOUND)'}" for x in v)
        print(f"  {k:18s} {v!s}{note}")
    if cfg.get("naming"):
        print(f"  example new file:  {L.render_name(cfg['naming'], {'title': 'Vibration for pain relief: a trial', 'authors': 'Smith, Anna; Berg, Lars; Chen, Wei', 'year': '2023'})}.pdf")


def cmd_fields(a) -> None:
    for k, (kind, desc) in L.FIELDS.items():
        print(f"  {k:18s} ({kind}) {desc}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect", help="read Zotero's settings (read-only)")
    d.add_argument("--prefs", help="path to a Zotero prefs.js")
    s = sub.add_parser("set", help="record settings as name=value pairs")
    s.add_argument("pairs", nargs="+")
    sub.add_parser("show", help="show the current settings")
    sub.add_parser("fields", help="what each setting means")
    a = ap.parse_args()
    {"detect": cmd_detect, "set": cmd_set, "show": cmd_show, "fields": cmd_fields}[a.cmd](a)


if __name__ == "__main__":
    main()
