#!/usr/bin/env python3
"""Report which research API keys are available - never prints key values.

Usage:
    python3 lit-review/scripts/check_keys.py          # which keys are set, and from which file
    python3 lit-review/scripts/check_keys.py --ping   # plus one tiny test request per service
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _keys  # noqa: E402

KEYS = [
    ("EMAIL", "Contact email (PubMed, CrossRef, OpenAlex, Unpaywall polite pools)", True),
    ("NCBI_API_KEY", "PubMed / NCBI E-utilities", False),
    ("ELSEVIER_API_KEY", "Scopus search + Elsevier full-text (ScienceDirect)", False),
    ("ELSEVIER_INSTTOKEN", "Elsevier institutional token (optional, off-campus full text)", False),
    ("WOS_API_KEY", "Web of Science Starter API", False),
    ("IEEE_API_KEY", "IEEE Xplore metadata API", False),
    ("OPENALEX_API_KEY", "OpenAlex (optional, higher rate limits)", False),
    ("ZOTERO_API_KEY", "Zotero Web API (read access to library + files)", False),
    ("ZOTERO_USER_ID", "Zotero numeric user ID (or use ZOTERO_GROUP_ID)", False),
    ("ZOTERO_GROUP_ID", "Zotero group library ID (optional)", False),
]


def ping() -> None:
    import _deps
    _deps.require("requests")
    import requests
    ua = {"User-Agent": _keys.user_agent()}
    tests = []
    if _keys.get("NCBI_API_KEY"):
        tests.append(("PubMed", lambda: requests.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params={"db": "pubmed", "term": "pain", "retmax": 0,
                    "api_key": _keys.get("NCBI_API_KEY")}, headers=ua, timeout=20, allow_redirects=False)))
    if _keys.get("ELSEVIER_API_KEY"):
        tests.append(("Scopus", lambda: requests.get(
            "https://api.elsevier.com/content/search/scopus",
            params={"query": "TITLE(pain)", "count": 1},
            headers={**ua, "X-ELS-APIKey": _keys.get("ELSEVIER_API_KEY"),
                     "Accept": "application/json"}, timeout=20, allow_redirects=False)))
    if _keys.get("WOS_API_KEY"):
        tests.append(("Web of Science", lambda: requests.get(
            "https://api.clarivate.com/apis/wos-starter/v1/documents",
            params={"q": "TS=pain", "limit": 1, "db": "WOS"},
            headers={**ua, "X-ApiKey": _keys.get("WOS_API_KEY")}, timeout=20, allow_redirects=False)))
    if _keys.get("IEEE_API_KEY"):
        tests.append(("IEEE", lambda: requests.get(
            "https://ieeexploreapi.ieee.org/api/v1/search/articles",
            params={"querytext": "pain", "max_records": 1, "apikey": _keys.get("IEEE_API_KEY")},
            headers=ua, timeout=20, allow_redirects=False)))
    if _keys.get("ZOTERO_API_KEY"):
        tests.append(("Zotero", lambda: requests.get(
            "https://api.zotero.org/keys/current",
            headers={**ua, "Zotero-API-Key": _keys.get("ZOTERO_API_KEY")}, timeout=20, allow_redirects=False)))
    if _keys.email():
        tests.append(("Unpaywall", lambda: requests.get(
            "https://api.unpaywall.org/v2/10.1038/nature12373",
            params={"email": _keys.email()}, headers=ua, timeout=20, allow_redirects=False)))
    tests.append(("OpenAlex", lambda: requests.get(
        "https://api.openalex.org/works/doi:10.1038/nature12373", headers=ua, timeout=20, allow_redirects=False)))
    print("\nConnectivity:")
    for name, fn in tests:
        try:
            r = fn()
            print(f"  {name:16s} HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {name:16s} FAILED - {type(exc).__name__}: {_keys.redact(str(exc))[:100]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ping", action="store_true")
    a = ap.parse_args()
    src = _keys.load()
    print(f"Key file: {src}\n")
    if src.startswith("("):
        print("Set up the key file for this project with:\n"
              "  python3 lit-review/scripts/keys_setup.py find     (look for existing ones)\n"
              "  python3 lit-review/scripts/keys_setup.py --help   (all options)\n")
    for name, desc, rec in KEYS:
        v = _keys.get(name)
        mark = "set    " if v else ("MISSING" if rec else "-      ")
        print(f"  [{mark}] {name:20s} {desc}")
    if _keys.get("ZOTERO_STORAGE_DIR"):
        print("\nNote: ZOTERO_STORAGE_DIR in the key file is no longer used - folder locations now live in "
              "the project's library settings (library_setup.py, setup-library skill). You can delete that line.")
    if a.ping:
        ping()


if __name__ == "__main__":
    main()
