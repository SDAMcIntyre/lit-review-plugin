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
    O lit-review/shortlist.csv --ids r1a2b3c4 r5e6f7a8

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
        c = requests.get(f"{base}/items/{match[0]['key']}/children", params={"format": "json"}, timeout=10)
        pdf = c.status_code == 200 and any(x.get("data", {}).get("contentType") == "application/pdf"
                                           for x in c.json())
        return "pdf" if pdf else "item"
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
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()

    cfg = LIB.load()
    browser = a.browser or cfg.get("browser") or ""
    proxy = "" if a.no_proxy else cfg.get("proxy_prefix", "")
    recs, _ = read_rows(a.csv)
    st = Path(a.status)
    if not st.exists():
        sys.exit(f"No {st} yet - run fetch_pdfs.py first.")
    found = {r["id"] for r in read_rows(st)[0] if r.get("status") == "found"}
    todo = [r for r in recs if r["id"] not in found and (not a.ids or r["id"] in a.ids)]
    if not todo:
        print("No missing papers to open.")
        return
    log = st.parent / "open_papers_log.csv"
    new_log = not log.exists()
    print(f"{len(todo)} papers to open in {browser or 'your default browser'}" + (f" via proxy {proxy}" if proxy else "") + ".")
    print("Save each one with the Zotero Connector (or into your library folder).\n")
    with open(log, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_log:
            w.writerow(["id", "time", "action", "in_zotero", "url"])
        i = 0
        while i < len(todo):
            group = todo[i:i + max(1, a.tabs)]
            for r in group:
                url = PUB.best(r, proxy, direct=not a.doi_only)
                print(f"  [{i + 1}/{len(todo)}] {r.get('title', '')[:90]} ({r.get('year', '')})\n      {url}")
                open_url(url, browser)
                i += 1
            ans = input("Enter = next, s = skip these, q = quit: ").strip().lower()
            for r in group:
                zs = zotero_has(r) if a.check_zotero else ""
                if zs:
                    print(f"      Zotero: {zs} - {r.get('title', '')[:60]}")
                w.writerow([r["id"], datetime.now().isoformat(timespec="seconds"),
                            "skipped" if ans == "s" else "opened", zs, PUB.best(r, proxy, direct=not a.doi_only)])
            fh.flush()
            if ans == "q":
                break
    print(f"\nLogged to {log}. Tell Claude when you are done - it re-checks the library for the new PDFs.")


if __name__ == "__main__":
    main()
