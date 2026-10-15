#!/usr/bin/env python3
"""Open the papers that still need a PDF in your own browser (run by you in Terminal).

Uses your normal browser session - your library login and the Zotero Connector - and no
Claude time. Each paper opens at the publisher's direct PDF link when one is known
(_publishers.py), otherwise at its DOI, routed through your library proxy prefix when
library.json has one. Save each paper with the Zotero Connector (or into your library
folder), then tell Claude; the next fetch_pdfs.py run finds them.

Usage (from the project root; O = python3 lit-review/scripts/open_papers.py):
    O lit-review/shortlist.csv                 one at a time: Enter = next, s = skip, q = quit
    O lit-review/shortlist.csv --tabs 5        open 5 at a time, Enter for the next 5
    O lit-review/shortlist.csv --doi-only      DOI links only (if a direct link fails)
    O lit-review/shortlist.csv --check-zotero  after each paper, check Zotero's local API
                                               (Zotero running, local API enabled) for it
    O lit-review/shortlist.csv --ids r1a2b3c4,r5e6f7a8   (comma- or space-separated; in zsh write
                                               --ids "$ids" - an unquoted $ids is passed as one word)
    O lit-review/shortlist.csv --batch 5       no questions: open the next 5 papers not opened yet,
                                               then exit (for Claude, or one batch at a time)
    O lit-review/shortlist.csv --batch 5 --reopen   ... starting again from the first missing paper

Papers are opened grouped by publisher, so you stay on one site (and one login) at a time.
Reads lit-review/pdfs/pdf_status.csv to know which papers are missing. Writes
lit-review/pdfs/open_papers_log.csv (id, time, action, in Zotero).
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows  # noqa: E402
import _library as LIB  # noqa: E402
import _publishers as PUB  # noqa: E402


def open_url(url: str, browser: str) -> None:
    if sys.platform == "darwin" and browser:
        r = subprocess.run(["open", "-a", browser, url], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"Could not open {browser!r}: {r.stderr.strip()} - pass --browser \"<app name>\" "
                     "or set browser in library.json (empty = your default browser).")
    elif not webbrowser.open(url):
        sys.exit("Could not open a browser - open the links in lit-review/pdfs/missing_pdfs.md yourself.")


def zotero_has(rec: dict) -> str:
    """'pdf' / 'item' / 'no' / 'unknown' via Zotero's local API (read-only)."""
    import requests
    base = "http://localhost:23119/api/users/0"
    q = rec.get("doi") or rec.get("title", "")
    try:
        r = requests.get(f"{base}/items", params={"q": q, "qmode": "everything", "format": "json",
                                                  "itemType": "-attachment", "limit": 5}, timeout=10)
        if r.status_code != 200:
            return "unknown"
        doi = (rec.get("doi") or "").lower()
        title = " ".join((rec.get("title") or "").lower().split())
        match = [it for it in r.json() if it.get("data", {}).get("itemType") not in ("attachment", "note") and (
            (doi and (it["data"].get("DOI") or "").lower() == doi)
            or " ".join((it["data"].get("title") or "").lower().split()) == title)]
        if not match:
            return "no"
        for it in match:  # duplicate items: the PDF may hang under any of them
            c = requests.get(f"{base}/items/{it['key']}/children", params={"format": "json"}, timeout=10)
            if c.status_code == 200 and any(x.get("data", {}).get("contentType") == "application/pdf"
                                            for x in c.json()):
                return "pdf"
        return "item"
    except requests.RequestException:
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--status", default="lit-review/pdfs/pdf_status.csv")
    ap.add_argument("--tabs", type=int, default=1, help="papers to open at once")
    ap.add_argument("--doi-only", action="store_true")
    ap.add_argument("--no-proxy", action="store_true")
    ap.add_argument("--browser", default=None, help="macOS app name (default: library.json, else your default browser)")
    ap.add_argument("--check-zotero", action="store_true")
    ap.add_argument("--ids", nargs="*", help="only these record ids (space- or comma-separated)")
    ap.add_argument("--batch", type=int, default=0,
                    help="open the next N papers not opened before (see the log) and exit, without questions")
    ap.add_argument("--reopen", action="store_true", help="with --batch: ignore the log and start from the first")
    a = ap.parse_args()
    ids = {x for v in (a.ids or []) for x in v.replace(",", " ").split()}

    cfg = LIB.load()
    browser = a.browser or cfg.get("browser") or ""
    proxy = "" if a.no_proxy else cfg.get("proxy_prefix", "")
    recs, _ = read_rows(a.csv)
    st = Path(a.status)
    if not st.exists():
        sys.exit(f"No {st} yet - run fetch_pdfs.py first.")
    done = {r["id"] for r in read_rows(st)[0] if r.get("status") in ("found", "abstract-only")}
    if ids and not ids & {r["id"] for r in recs}:
        sys.exit(f"None of the --ids is in {a.csv}: {', '.join(sorted(ids))[:200]}")
    todo = [r for r in recs if r["id"] not in done and (not ids or r["id"] in ids)]
    todo.sort(key=lambda r: (PUB.publisher(r) or "~", r.get("title", "")))   # one site at a time
    log = st.parent / "open_papers_log.csv"
    new_log = not log.exists()
    if a.batch:
        opened = set() if a.reopen or new_log else \
            {r["id"] for r in read_rows(log)[0] if r.get("action") == "opened"}
        left = [r for r in todo if r["id"] not in opened]
        todo, rest = left[:a.batch], len(left) - a.batch
    elif not sys.stdin.isatty():
        sys.exit("Not interactive: use --batch N to open the next N papers without questions.")
    if not todo:
        print("No missing papers to open." + (" (All have been opened before - add --reopen to start again.)"
                                              if a.batch and not a.reopen else ""))
        return
    pii = PUB.load_pii(st.parent / ".crossref_pii.json")
    print(f"{len(todo)} papers to open in {browser or 'your default browser'}" + (f" via proxy {proxy}" if proxy else "") + ".")
    print("Save each one with the Zotero Connector (or into your library folder).\n")
    with open(log, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_log:
            w.writerow(["id", "time", "action", "in_zotero", "url"])
        i = 0
        while i < len(todo):
            group = todo[i:i + (len(todo) if a.batch else max(1, a.tabs))]
            for r in group:
                lk = PUB.links(r, proxy, pii)
                url = PUB.best(r, proxy, direct=not a.doi_only, pii=pii)
                print(f"  [{i + 1}/{len(todo)}] {lk['publisher'] or '?'}: {r.get('title', '')[:80]} "
                      f"({r.get('year', '')})\n      {url}")
                for note in (lk["by_hand"], lk["hint"]):
                    if note:
                        print(f"      NOTE: {note}")
                open_url(url, browser)
                i += 1
            ans = "" if a.batch else input("Enter = next, s = skip these, q = quit: ").strip().lower()
            for r in group:
                zs = zotero_has(r) if a.check_zotero else ""
                if zs:
                    print(f"      Zotero: {zs} - {r.get('title', '')[:60]}")
                w.writerow([r["id"], datetime.now().isoformat(timespec="seconds"),
                            "skipped" if ans == "s" else "opened", zs,
                            PUB.best(r, proxy, direct=not a.doi_only, pii=pii)])
            fh.flush()
            if ans == "q":
                break
    if a.batch and rest > 0:
        print(f"\n{rest} more not opened yet - run the same command again for the next {min(a.batch, rest)}.")
    print(f"\nLogged to {log}. Tell Claude when you are done - it re-checks the library for the new PDFs.")


if __name__ == "__main__":
    main()
