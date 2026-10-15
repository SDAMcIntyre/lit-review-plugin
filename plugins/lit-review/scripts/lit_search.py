#!/usr/bin/env python3
"""Run literature-database queries from a queries.json file and save the results.

Databases: pubmed, scopus, wos (Web of Science Starter), ieee (IEEE Xplore).
ACM Digital Library, CINAHL, PsycINFO etc. have no usable API - export manually.

Usage:
  (from the project root)
    python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --count-only
    python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --sample 50 --sample-above 1000
    python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --out lit-review/exports
    python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --id P1 S1 --skip-existing
    python3 lit-review/scripts/lit_search.py --queries lit-review/queries.json --max 3000 --yes

queries.json - a list of objects:
    [
      {"id": "P1", "db": "pubmed", "query": "(wearable[tiab]) AND pain[tiab]",
       "date_from": "2015-01-01", "date_to": "2026-12-31", "note": "concept A x B"},
      {"id": "S1", "db": "scopus", "query": "TITLE-ABS-KEY(wearable AND pain)"}
    ]
Optional per query: date_from / date_to (YYYY or YYYY-MM-DD), "allow_large": true.

Modes:
  --count-only   hit counts only (fast; use for testing query variants)
  --sample N     download ~N records spread evenly across each query's result list
                 into <out>/_samples/ - for estimating precision before a full download
                 (add --sample-above H to count everything but sample only queries > H hits).
                 Samples can only reach the first 5,000 (Scopus) / 10,000 (PubMed) results.
  (default)      full download

Queries whose hit count exceeds --max (default 1500) are NOT downloaded unless
--yes is given or the query has "allow_large": true. The script never waits for
keyboard input.

Outputs: <out>/<id>.nbib (PubMed, MEDLINE format) or <out>/<id>.ris (others),
and a run log appended to <out>/search_log.csv after every query. Incomplete downloads
are kept as <id>.ris.part / <id>.nbib.part (ignored by build_corpus) so --skip-existing
retries them. A missing key only affects that database's queries.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _deps  # noqa: E402
_deps.require("requests")
import requests  # noqa: E402
import _keys  # noqa: E402
import _library as LIB  # noqa: E402

S = requests.Session()
S.headers["User-Agent"] = _keys.user_agent()


def _get(url, *, params=None, headers=None, timeout=60, tries=4):
    for i in range(tries):
        # keys travel in headers/params: never follow a redirect to another host with them
        r = S.get(url, params=params, headers=headers, timeout=timeout, allow_redirects=False)
        if r.is_redirect:
            raise RuntimeError(f"unexpected redirect from {url.split('?')[0]} - not followed (keys are not "
                               "sent to other hosts)")
        if r.status_code in (429, 500, 502, 503, 504) and i < tries - 1:
            time.sleep(2 ** i * 2)
            continue
        r.raise_for_status()
        return r
    return r


def _year(d: str | None) -> str:
    return (d or "")[:4]


def _ris(rec: dict) -> str:
    lines = [f"TY  - {rec.get('TY', 'JOUR')}"]
    for tag in ("TI", "T2", "PY", "VL", "IS", "SP", "DO", "AN", "AB", "UR", "KW", "M3", "DB"):
        v = rec.get(tag)
        if not v:
            continue
        for item in (v if isinstance(v, list) else [v]):
            item = " ".join(str(item).split())
            if item:
                lines.append(f"{tag}  - {item}")
        if tag == "TI":
            for a in rec.get("AU", []):
                if a:
                    lines.append(f"AU  - {a}")
    lines.append("ER  - ")
    return "\n".join(lines) + "\n\n"


# Each database provides:
#   count(q)                  -> (hits, ctx)
#   fetch(q, ctx, offset, n)  -> (text, records_in_text)   records starting at offset (0-based)
#   PAGE                      largest page size

# ---------------------------------------------------------------- PubMed
class PubMed:
    PAGE, EXT, MAX_OFFSET = 500, ".nbib", 9999
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"

    def __init__(self):
        self.key = _keys.get("NCBI_API_KEY")

    def count(self, q):
        p = {"db": "pubmed", "term": q["query"], "usehistory": "y", "retmax": 0}
        if self.key:
            p["api_key"] = self.key
        if _keys.email():
            p["email"] = _keys.email()
        if q.get("date_from") or q.get("date_to"):
            p.update(datetype="pdat",
                     mindate=(q.get("date_from") or "1800").replace("-", "/"),
                     maxdate=(q.get("date_to") or str(date.today().year)).replace("-", "/"))
        root = ET.fromstring(_get(self.base + "esearch.fcgi", params=p).text)
        err = root.find("ErrorList")
        if err is not None:
            raise ValueError("PubMed query error: " + "; ".join(f"{e.tag} {e.text}" for e in err))
        return int(root.findtext("Count", "0")), (root.findtext("WebEnv"), root.findtext("QueryKey"))

    def fetch(self, q, ctx, offset, n):
        fp = {"db": "pubmed", "WebEnv": ctx[0], "query_key": ctx[1], "retstart": offset,
              "retmax": n, "rettype": "medline", "retmode": "text"}
        if self.key:
            fp["api_key"] = self.key
        txt = _get(self.base + "efetch.fcgi", params=fp, timeout=120).text.strip()
        time.sleep(0.12 if self.key else 0.4)
        return txt + "\n\n", txt.count("\nPMID- ") + (1 if txt.startswith("PMID- ") else 0)


# ---------------------------------------------------------------- Scopus
class Scopus:
    PAGE, EXT, MAX_OFFSET = 25, ".ris", 4999
    url = "https://api.elsevier.com/content/search/scopus"

    def __init__(self):
        self.h = {"X-ELS-APIKey": _keys.get("ELSEVIER_API_KEY", required=True),
                  "Accept": "application/json"}
        if _keys.get("ELSEVIER_INSTTOKEN"):
            self.h["X-ELS-Insttoken"] = _keys.get("ELSEVIER_INSTTOKEN")
        self.views: dict[str, str] = {}

    def _query(self, q):
        query = q["query"]
        if q.get("date_from"):
            query = f"({query}) AND PUBYEAR > {int(_year(q['date_from'])) - 1}"
        if q.get("date_to"):
            query = f"({query}) AND PUBYEAR < {int(_year(q['date_to'])) + 1}"
        return query

    def count(self, q):
        j = _get(self.url, params={"query": self._query(q), "count": 1}, headers=self.h).json()
        return int(j.get("search-results", {}).get("opensearch:totalResults", 0)), None

    def _view(self, q):
        key = q.get("id", "")
        if key not in self.views:
            # COMPLETE (with abstracts) needs an entitled request (campus/VPN or insttoken)
            view = "STANDARD"
            for _ in range(2):
                r = S.get(self.url, params={"query": self._query(q), "count": 1, "view": "COMPLETE"},
                          headers=self.h, timeout=60, allow_redirects=False)
                if r.status_code == 429:
                    time.sleep(3)
                    continue
                view = "COMPLETE" if r.status_code == 200 else "STANDARD"
                break
            self.views[key] = view
        return self.views[key]

    def page(self, q):
        return 25 if self._view(q) == "COMPLETE" else 200

    @staticmethod
    def _convert(entries):
        out = []
        for e in entries:
            if "error" in e:
                continue
            au = [f"{a.get('surname', '')}, {a.get('given-name', '')}".strip(", ")
                  for a in e.get("author", [])] or ([e["dc:creator"]] if e.get("dc:creator") else [])
            st = (e.get("subtypeDescription") or "").lower()
            out.append(_ris({
                "TY": "CONF" if "conference" in st else "JOUR",
                "TI": e.get("dc:title"), "AU": au, "T2": e.get("prism:publicationName"),
                "PY": _year(e.get("prism:coverDate")), "VL": e.get("prism:volume"),
                "IS": e.get("prism:issueIdentifier"), "SP": e.get("prism:pageRange"),
                "DO": e.get("prism:doi"), "AB": e.get("dc:description"), "AN": e.get("eid"),
                "KW": [k for k in (e.get("authkeywords") or "").split(" | ") if k],
                "M3": e.get("subtypeDescription"), "DB": "Scopus"}))
        return out

    def fetch(self, q, ctx, offset, n):
        r = _get(self.url, params={"query": self._query(q), "count": min(n, self.page(q)),
                                   "start": offset, "view": self._view(q)}, headers=self.h).json()
        recs = self._convert(r.get("search-results", {}).get("entry", []))
        time.sleep(0.3)
        return "".join(recs), len(recs)

    def fetch_all(self, q, n, fh):
        """Cursor pagination - needed above 5000 results."""
        got, cursor = 0, "*"
        while got < n:
            r = _get(self.url, params={"query": self._query(q), "count": self.page(q), "cursor": cursor,
                                       "view": self._view(q)}, headers=self.h).json().get("search-results", {})
            recs = self._convert(r.get("entry", []))
            if not recs:
                break
            fh.write("".join(recs))
            got += len(recs)
            nxt = r.get("cursor", {}).get("@next")
            if not nxt or nxt == cursor:
                break
            cursor = nxt
            time.sleep(0.3)
        return got


# ---------------------------------------------------------------- Web of Science Starter
class WoS:
    PAGE, EXT, MAX_OFFSET = 50, ".ris", 10 ** 9
    url = "https://api.clarivate.com/apis/wos-starter/v1/documents"

    def __init__(self):
        self.h = {"X-ApiKey": _keys.get("WOS_API_KEY", required=True)}

    def _params(self, q):
        query = q["query"]
        if q.get("date_from") or q.get("date_to"):
            query = (f"({query}) AND PY=({_year(q.get('date_from')) or 1900}-"
                     f"{_year(q.get('date_to')) or date.today().year})")
        return {"q": query, "db": q.get("wos_db", "WOS")}

    def count(self, q):
        j = _get(self.url, params={**self._params(q), "limit": 1, "page": 1}, headers=self.h).json()
        return int(j.get("metadata", {}).get("total", 0)), None

    def fetch(self, q, ctx, offset, n):
        # WoS pages by page number: use the page size n so offset maps onto a page boundary
        n = max(1, min(n, self.PAGE))
        page = offset // n + 1
        hits = _get(self.url, params={**self._params(q), "limit": n, "page": page},
                    headers=self.h).json().get("hits", [])
        out = []
        for x in hits:
            src, ids = x.get("source", {}), x.get("identifiers", {})
            pages = src.get("pages", {})
            out.append(_ris({
                "TY": "CONF" if "Proceedings" in " ".join(x.get("sourceTypes", [])) else "JOUR",
                "TI": x.get("title"),
                "AU": [a.get("wosStandard") or a.get("displayName")
                       for a in x.get("names", {}).get("authors", [])],
                "T2": src.get("sourceTitle"), "PY": src.get("publishYear"), "VL": src.get("volume"),
                "IS": src.get("issue"), "SP": pages.get("range") if isinstance(pages, dict) else None,
                "DO": ids.get("doi"), "AN": x.get("uid"),
                "KW": x.get("keywords", {}).get("authorKeywords"),
                "M3": "; ".join(x.get("types") or []), "DB": "Web of Science"}))
        time.sleep(0.25)
        return "".join(out), len(out)


# ---------------------------------------------------------------- IEEE Xplore
class IEEE:
    PAGE, EXT, MAX_OFFSET = 200, ".ris", 10 ** 9
    url = "https://ieeexploreapi.ieee.org/api/v1/search/articles"

    def __init__(self):
        self.key = _keys.get("IEEE_API_KEY", required=True)

    def _params(self, q):
        p = {"querytext": q["query"], "apikey": self.key}
        if q.get("date_from"):
            p["start_year"] = _year(q["date_from"])
        if q.get("date_to"):
            p["end_year"] = _year(q["date_to"])
        return p

    def count(self, q):
        return int(_get(self.url, params={**self._params(q), "max_records": 1}).json()
                   .get("total_records", 0)), None

    def fetch(self, q, ctx, offset, n):
        arts = _get(self.url, params={**self._params(q), "max_records": min(n, self.PAGE),
                                      "start_record": offset + 1}).json().get("articles", [])
        out = []
        for a in arts:
            ct = (a.get("content_type") or "").lower()
            terms = a.get("index_terms", {}).get("author_terms", {}).get("terms", [])
            sp = "-".join(x for x in (a.get("start_page"), a.get("end_page")) if x)
            out.append(_ris({
                "TY": "CONF" if "conference" in ct else "JOUR", "TI": a.get("title"),
                "AU": [LIB.family_given(x.get("full_name") or "") for x in a.get("authors", {}).get("authors", [])],
                "T2": a.get("publication_title"), "PY": a.get("publication_year"),
                "VL": a.get("volume"), "IS": a.get("issue"), "SP": sp, "DO": a.get("doi"),
                "AB": a.get("abstract"),
                "AN": f"IEEE:{a['article_number']}" if a.get("article_number") else None,
                "UR": a.get("pdf_url") if a.get("access_type") == "OPEN_ACCESS" else a.get("html_url"),
                "KW": terms, "DB": "IEEE Xplore"}))
        time.sleep(0.5)
        return "".join(out), len(out)


DBS = {"pubmed": PubMed, "scopus": Scopus, "wos": WoS, "ieee": IEEE}


def sample_offsets(n: int, want: int, chunk: int, max_offset: int) -> list[int]:
    """Start offsets of evenly spaced chunks covering ~want records of an n-record list."""
    last = min(n, max_offset + 1)
    if want >= last:
        return list(range(0, last, chunk))
    k = max(1, math.ceil(want / chunk))
    if k == 1:
        return [0]
    step = (last - chunk) / (k - 1)
    return sorted({int(round(i * step)) for i in range(k)})


def run_query(q, a, out: Path) -> dict:
    db = q.get("db", "").lower()
    row = {"run_at": datetime.now().isoformat(timespec="seconds"), "id": q.get("id"), "db": db,
           "mode": "count" if a.count_only else ("sample" if a.sample else "full"),
           "query": q.get("query"), "date_from": q.get("date_from", ""),
           "date_to": q.get("date_to", ""), "hits": "", "saved": 0, "file": "", "status": ""}
    if db not in DBS:
        row["status"] = "unknown_db"
        return row
    engine = DBS[db]()
    n, ctx = engine.count(q)
    row["hits"] = n
    if a.count_only or n == 0:
        row["status"] = "counted" if a.count_only else "ok"
        return row

    if a.sample and n <= a.sample_above:
        row["mode"], row["status"] = "count", "counted"
        return row
    if a.sample:
        sdir = out / "_samples"
        sdir.mkdir(parents=True, exist_ok=True)
        f = sdir / f"{q['id']}{engine.EXT}"
        chunk = 10
        got = 0
        with open(f, "w", encoding="utf-8") as fh:
            for off in sample_offsets(n, a.sample, chunk, engine.MAX_OFFSET):
                if db == "wos":
                    off = (off // chunk) * chunk
                txt, k = engine.fetch(q, ctx, off, chunk)
                fh.write(txt)
                got += k
        row.update(saved=got, file=str(f), status="sampled")
        return row

    cap = 10 ** 9 if (a.yes or q.get("allow_large")) else a.max
    if n > cap:
        row["status"] = f"over_max({a.max})_not_downloaded"
        return row
    f = out / f"{q['id']}{engine.EXT}"
    part = f.with_name(f.name + ".part")
    got = 0
    # Written to .part first: if the download is interrupted by an error, the .part file
    # stays (ignored by build_corpus) and --skip-existing retries the query next time.
    with open(part, "w", encoding="utf-8") as fh:
        if db == "scopus" and n > engine.MAX_OFFSET:
            got = engine.fetch_all(q, n, fh)
        else:
            size = engine.page(q) if db == "scopus" else engine.PAGE
            for off in range(0, min(n, engine.MAX_OFFSET + 1), size):
                txt, k = engine.fetch(q, ctx, off, size)
                if not k:
                    break
                fh.write(txt)
                got += k
    if got >= n:
        row["status"] = "ok"
    elif db == "pubmed" and n > PubMed.MAX_OFFSET:
        row["status"] = "partial_pubmed_10k_limit"
    elif n - got <= max(5, 0.02 * n):
        row["status"] = f"ok_short({got}/{n})"  # databases often report a few more than they return
    else:
        # stopped early without an error: keep it as .part so --skip-existing retries it
        row.update(saved=got, file=str(part), status=f"partial({got}/{n})_kept_as_part")
        return row
    part.replace(f)
    row.update(saved=got, file=str(f))
    if db == "scopus" and engine.views.get(q.get("id", "")) == "STANDARD":
        row["status"] += " (Scopus STANDARD view: no abstracts - off campus?)"
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queries", required=True)
    ap.add_argument("--out", default="lit-review/exports")
    ap.add_argument("--db", nargs="*")
    ap.add_argument("--id", nargs="*", help="only these query ids")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--count-only", action="store_true", help="report hit counts, download nothing")
    mode.add_argument("--sample", type=int, default=0, metavar="N",
                      help="download ~N records spread across each result list into <out>/_samples")
    ap.add_argument("--sample-above", type=int, default=0, metavar="H",
                    help="with --sample: only sample queries with more than H hits (others: count only)")
    ap.add_argument("--max", type=int, default=1500, help="skip full download above this many hits")
    ap.add_argument("--yes", action="store_true", help="download even above --max")
    ap.add_argument("--skip-existing", action="store_true", help="skip ids whose output file exists")
    a = ap.parse_args()

    queries = json.loads(Path(a.queries).read_text(encoding="utf-8"))
    if a.db:
        queries = [q for q in queries if q.get("db", "").lower() in a.db]
    if a.id:
        queries = [q for q in queries if q.get("id") in a.id]
    if not queries:
        sys.exit("No matching queries.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"Keys: {_keys.load()}")
    print(f"{'id':12s} {'db':7s} {'hits':>8s} {'saved':>7s}  status")
    fields = ["run_at", "id", "db", "mode", "query", "date_from", "date_to", "hits", "saved", "file", "status"]
    log = out / "search_log.csv"
    if log.exists():  # keep an existing log's header (older logs have no "mode" column)
        with open(log, newline="", encoding="utf-8-sig") as fh:
            fields = next(csv.reader(fh), None) or fields
    else:
        with open(log, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow(fields)
    total, broken, statuses = 0, set(), []
    for q in queries:
        base = {"run_at": datetime.now().isoformat(timespec="seconds"), "id": q.get("id"),
                "db": q.get("db"), "mode": "count" if a.count_only else ("sample" if a.sample else "full"),
                "query": q.get("query"), "date_from": q.get("date_from", ""), "date_to": q.get("date_to", "")}
        db = (q.get("db") or "").lower()
        if (a.skip_existing and not a.count_only and not a.sample
                and any((out / f"{q.get('id')}{e}").exists() for e in (".ris", ".nbib"))):
            row = {**base, "status": "skipped_existing"}
        elif db in broken:
            row = {**base, "status": "skipped (earlier missing key)"}
        else:
            try:
                row = run_query(q, a, out)
            except _keys.MissingKeyError as e:
                broken.add(db)
                row = {**base, "status": f"missing_key {e.name}"}
            except requests.HTTPError as e:
                row = {**base, "status": f"http_{e.response.status_code}"}
            except KeyboardInterrupt:
                print("Interrupted - progress so far is logged.")
                break
            except Exception as e:  # noqa: BLE001
                row = {**base, "status": _keys.redact(f"error: {type(e).__name__}: {str(e)[:200]}")}
        print(f"{str(row.get('id')):12s} {str(row.get('db')):7s} {str(row.get('hits', '')):>8s} "
              f"{row.get('saved', 0):>7}  {row['status']}")
        with open(log, "a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore").writerow(row)
        total += int(row.get("hits") or 0)
        statuses.append(row["status"])
    print(f"\nTotal hits across these queries (before de-duplication): {total:,}")
    print(f"Logged to {log}")
    if broken:
        print("Some databases were skipped because a key is missing - see the setup-keys step.")
    failed = [s for s in statuses if s.startswith(("http_", "error", "missing_key", "partial", "unknown_db"))]
    if failed:
        sys.exit(f"{len(failed)} query/queries did not complete - see the status column in {log}.")


if __name__ == "__main__":
    main()
