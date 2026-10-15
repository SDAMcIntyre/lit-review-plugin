#!/usr/bin/env python3
"""Merge search exports into one de-duplicated corpus CSV (optionally fill abstracts).

Reads every .ris, .nbib/.medline/.txt (PubMed MEDLINE) and .bib file under the given
folders (API output and manual exports alike; sub-folders starting with "_" such as
_samples/ are skipped), de-duplicates by DOI, then PMID, then normalised title + year,
and writes the CSV that the ranking, PDF and summary steps use.

Usage (from the project root):
    python3 lit-review/scripts/build_corpus.py lit-review/exports lit-review/manual --out lit-review/corpus.csv
    python3 lit-review/scripts/build_corpus.py lit-review/exports lit-review/manual --out lit-review/corpus.csv --enrich

--enrich (needs internet) fills missing abstracts, DOIs and years from OpenAlex, then
CrossRef. Results are cached in <out>.enrich_cache.json, so an interrupted run resumes
and later offline rebuilds keep the enriched values.

Re-running is safe: record ids stay stable (matched to the existing corpus by id, DOI,
PMID or title + year), any columns added later (scores, categories, notes) are kept,
and base fields filled earlier (e.g. enriched abstracts) are not blanked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows, write_rows  # noqa: E402

BASE_COLS = ["id", "title", "authors", "year", "journal", "doi", "pmid", "type",
             "abstract", "keywords", "url", "databases", "source_files"]


def norm_doi(d: str) -> str:
    d = (d or "").strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", d)
    m = re.search(r"10\.\d{4,9}/\S+", d)
    return m.group(0).rstrip(".,;") if m else ""


_US = {"fibre": "fiber", "fibres": "fibers", "centre": "center", "centres": "centers", "metre": "meter",
       "metres": "meters", "litre": "liter", "theatre": "theater", "calibre": "caliber", "grey": "gray",
       "ageing": "aging", "programme": "program", "programmes": "programs", "analogue": "analog",
       "catalogue": "catalog", "dialogue": "dialog", "aluminium": "aluminum", "tumour": "tumor",
       "tumours": "tumors", "behaviour": "behavior", "behaviours": "behaviors", "behavioural": "behavioral",
       "colour": "color", "colours": "colors", "odour": "odor", "odours": "odors", "favour": "favor",
       "favourable": "favorable", "humour": "humor", "labour": "labor", "flavour": "flavor",
       "neighbour": "neighbor", "neighbouring": "neighboring", "vapour": "vapor", "rumour": "rumor"}
_US_PREFIX = (("haem", "hem"), ("anaem", "anem"), ("paed", "ped"), ("orthopaed", "orthoped"),
              ("oedem", "edem"), ("oestr", "estr"), ("oesoph", "esoph"), ("foet", "fet"), ("anaesth", "anesth"),
              ("sulph", "sulf"), ("leukaem", "leukem"), ("ischaem", "ischem"), ("diarrhoe", "diarrhe"))


def _us(w: str) -> str:
    """British -> US spelling for one lower-case word (title matching only)."""
    if w in _US:
        return _US[w]
    for gb, us in _US_PREFIX:
        if w.startswith(gb):
            return us + w[len(gb):]
    return re.sub(r"(?<=\w{2})(is|ys)(e|es|ed|ing|ation|ations)$", lambda m: m.group(1)[0] + "z" + m.group(2), w)


def norm_title(t: str) -> str:
    """Case-folded, accent-stripped, punctuation-free title with US spelling; keeps non-Latin scripts.

    Hyphens split words ('NERVE-FIBER' = 'Nerve fibre'), and British spellings are mapped to US ones,
    so the same paper from PubMed and Web of Science gets the same key."""
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).casefold()
    return " ".join(_us(w) for w in re.findall(r"\w+", t))


def ty_key(r: dict) -> str:
    return f"{norm_title(r.get('title', ''))}|{r.get('year', '')}"


def _db_from_name(name: str) -> str:
    n = name.lower()
    for key, db in (("pubmed", "PubMed"), ("medline", "PubMed"), ("scopus", "Scopus"),
                    ("wos", "Web of Science"), ("webofscience", "Web of Science"), ("ieee", "IEEE Xplore"),
                    ("acm", "ACM"), ("cinahl", "CINAHL"), ("psycinfo", "PsycINFO"), ("embase", "Embase")):
        if key in n:
            return db
    return ""


# ------------------------------------------------------------------ parsers
def parse_ris(text: str, src: str) -> list[dict]:
    recs, cur = [], None
    for line in text.splitlines():
        line = line.rstrip("\r")
        m = re.match(r"^([A-Z][A-Z0-9])  -( (.*))?$", line)
        if not m:
            if cur is not None and line.strip() and cur.get("_last"):
                cur[cur["_last"]][-1] += " " + line.strip()
            continue
        tag, val = m.group(1), (m.group(3) or "").strip()
        if tag == "TY":
            cur = {"_last": None, "TY": [val]}
            continue
        if cur is None:
            continue
        if tag == "ER":
            recs.append(_from_ris(cur, src))
            cur = None
            continue
        cur.setdefault(tag, []).append(val)
        cur["_last"] = tag
    return recs


def _from_ris(r: dict, src: str) -> dict:
    g = lambda *tags: next((r[t][0] for t in tags if r.get(t)), "")  # noqa: E731
    doi = norm_doi(g("DO") or " ".join(r.get("UR", [])) or g("M3"))
    db = g("DB") or _db_from_name(src)
    is_pubmed = "pubmed" in db.lower() or "medline" in db.lower()
    pmid = ""
    for x in r.get("AN", []) + r.get("C1", []):
        x = x.replace("PMID:", "").strip()
        if is_pubmed and x.isdigit() and len(x) <= 9:
            pmid = x
            break
    yr = re.search(r"\d{4}", g("PY", "Y1", "DA") or "")
    m3 = g("M3") if not norm_doi(g("M3")) else ""   # document type (Scopus/WoS), unless it holds a DOI
    return {
        "title": g("TI", "T1", "CT"), "authors": "; ".join(r.get("AU", []) or r.get("A1", [])),
        "year": yr.group(0) if yr else "", "journal": g("T2", "JO", "JF", "JA", "BT"), "doi": doi,
        "pmid": pmid, "type": "; ".join(x for x in (g("TY"), m3) if x), "abstract": " ".join(r.get("AB", []) or r.get("N2", [])),
        "keywords": "; ".join(r.get("KW", [])), "url": g("UR"), "databases": db, "source_files": src,
    }


def parse_medline(text: str, src: str) -> list[dict]:
    recs = []
    text = text.replace("\r\n", "\n")
    for block in re.split(r"\n\s*\n(?=PMID- )", "\n" + text.strip()):
        if "PMID- " not in block:
            continue
        f: dict[str, list[str]] = {}
        last = None
        for line in block.splitlines():
            m = re.match(r"^([A-Z]{2,4})\s*- (.*)$", line)
            if m:
                last = m.group(1)
                f.setdefault(last, []).append(m.group(2).strip())
            elif last and line.startswith("      "):
                f[last][-1] += " " + line.strip()
        g = lambda t: (f.get(t) or [""])[0]  # noqa: E731
        doi = next((norm_doi(x) for x in f.get("LID", []) + f.get("AID", []) if "[doi]" in x), "")
        yr = re.search(r"\d{4}", g("DP"))
        recs.append({
            "title": g("TI") or g("BTI"), "authors": "; ".join(f.get("FAU", []) or f.get("AU", [])),
            "year": yr.group(0) if yr else "", "journal": g("JT") or g("TA"), "doi": doi, "pmid": g("PMID"),
            "type": "; ".join(f.get("PT", [])), "abstract": " ".join(f.get("AB", [])),
            "keywords": "; ".join(f.get("OT", []) + f.get("MH", [])),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{g('PMID')}/", "databases": "PubMed",
            "source_files": src,
        })
    return recs


def parse_bib(text: str, src: str) -> list[dict]:
    try:
        import bibtexparser  # type: ignore
    except ImportError:
        sys.exit(f"{src} is a BibTeX file: install bibtexparser (python3 -m pip install bibtexparser) "
                 "or export it as RIS - otherwise its records would be missing from the corpus.")
    try:
        entries = bibtexparser.loads(text).entries  # v1 API
    except AttributeError:
        entries = [{**{k: v.value for k, v in e.fields_dict.items()}, "ENTRYTYPE": e.entry_type}
                   for e in bibtexparser.parse_string(text).entries]  # v2 API
    out = []
    for e in entries:
        clean = lambda k: re.sub(r"[{}]", "", str(e.get(k, "") or "")).strip()  # noqa: E731
        out.append({
            "title": clean("title"), "authors": clean("author").replace(" and ", "; "),
            "year": clean("year"), "journal": clean("journal") or clean("booktitle"),
            "doi": norm_doi(clean("doi") or clean("url")), "pmid": clean("pmid"),
            "type": e.get("ENTRYTYPE", ""), "abstract": clean("abstract"),
            "keywords": clean("keywords"), "url": clean("url"),
            "databases": _db_from_name(src) or (
                "ACM" if (clean("doi").startswith("10.1145") or "association for computing machinery"
                          in clean("publisher").lower() or "acm.org" in clean("url").lower()) else ""),
            "source_files": src,
        })
    return out


def load_all(folders: list[str]) -> list[dict]:
    recs = []
    for folder in folders:
        if not Path(folder).exists():
            print(f"  (folder not found, skipped: {folder})")
            continue
        for p in sorted(Path(folder).rglob("*")):
            if not p.is_file() or any(part.startswith("_") for part in p.relative_to(folder).parts):
                continue
            ext = p.suffix.lower()
            if ext not in (".ris", ".nbib", ".medline", ".txt", ".bib"):
                continue
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            head = text.lstrip()
            if ext == ".ris" or (ext == ".txt" and head.startswith("TY  -")):
                got = parse_ris(text, p.name)
            elif ext in (".nbib", ".medline") or (ext == ".txt" and head.startswith("PMID-")):
                got = parse_medline(text, p.name)
            elif ext == ".bib":
                got = parse_bib(text, p.name)
            else:
                print(f"  {p.name}: SKIPPED - a .txt file that is neither RIS nor MEDLINE", file=sys.stderr)
                continue
            if not got and text.strip():
                sys.exit(f"{p}: no records could be read from a non-empty file - check its format.")
            for r in got:
                r["databases"] = r["databases"] or p.stem
            print(f"  {p.name}: {len(got)} records")
            recs += got
    return recs


# ------------------------------------------------------------------ dedup
def merge(a: dict, b: dict) -> dict:
    for k in BASE_COLS:
        if k in ("databases", "source_files"):
            vals = sorted({x for x in (a.get(k, "") + "; " + b.get(k, "")).split("; ") if x})
            a[k] = "; ".join(vals)
        elif k != "id" and len(str(b.get(k) or "")) > len(str(a.get(k) or "")):
            a[k] = b[k]
    return a


def dedupe(recs: list[dict]) -> tuple[list[dict], dict]:
    out: list[dict] = []
    by_doi: dict[str, int] = {}
    by_pmid: dict[str, int] = {}
    by_ty: dict[str, int] = {}
    stats = {"loaded": len(recs), "no_title": 0, "doi": 0, "pmid": 0, "title_year": 0}
    for r in recs:
        if not norm_title(r.get("title", "")):
            stats["no_title"] += 1
            continue
        keys = [("doi", r.get("doi"), by_doi), ("pmid", r.get("pmid"), by_pmid),
                ("title_year", ty_key(r), by_ty)]
        hit = next(((name, idx[k]) for name, k, idx in keys if k and k in idx), None)
        if hit and hit[0] == "title_year" and r.get("doi") and out[hit[1]].get("doi") \
                and r["doi"] != out[hit[1]]["doi"]:
            hit = None  # same title and year but different DOIs: distinct papers (e.g. "Editorial")
        if hit:
            stats[hit[0]] += 1
            i = hit[1]
            merge(out[i], r)
        else:
            out.append(dict(r))
            i = len(out) - 1
        t = out[i]
        for k, idx in ((t.get("doi"), by_doi), (t.get("pmid"), by_pmid), (ty_key(t), by_ty)):
            if k:
                idx.setdefault(k, i)
    stats["unique"] = len(out)
    return out, stats


def assign_ids(recs: list[dict], old_rows: list[dict]) -> int:
    """Reuse ids from the existing corpus; new records get a 12-hex id. Returns #reused."""
    old_by = {}
    for o in old_rows:
        for k in (("id", o.get("id")), ("doi", o.get("doi")), ("pmid", o.get("pmid")), ("ty", ty_key(o))):
            if k[1] and k[1] != "|":
                old_by.setdefault(k, o)
    used, reused = set(), 0
    for r in recs:
        prev = None
        for k in (("doi", r.get("doi")), ("pmid", r.get("pmid")), ("ty", ty_key(r))):
            if k[1] and k in old_by and old_by[k]["id"] not in used:
                prev = old_by[k]
                break
        if prev:
            r["id"] = prev["id"]
            r["_prev"] = prev
            reused += 1
        else:
            basis = r.get("doi") or r.get("pmid") or ty_key(r)
            rid = "r" + hashlib.sha1(basis.encode()).hexdigest()[:12]
            n = 1
            while rid in used or ("id", rid) in old_by:
                rid = "r" + hashlib.sha1(f"{basis}#{n}".encode()).hexdigest()[:12]
                n += 1
            r["id"] = rid
        used.add(r["id"])
    return reused


# ------------------------------------------------------------------ enrichment
def enrich(recs: list[dict], cache_path: Path) -> int:
    import _deps
    _deps.require("requests")
    import requests
    import _keys
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    s = requests.Session()
    s.headers["User-Agent"] = _keys.user_agent()
    params = {"mailto": _keys.email()} if _keys.email() else {}   # CrossRef + OpenAlex polite pool
    oa_params = dict(params)
    if _keys.get("OPENALEX_API_KEY"):
        oa_params["api_key"] = _keys.get("OPENALEX_API_KEY")      # OpenAlex only - never sent to CrossRef
    todo = [r for r in recs if not r.get("abstract") and (r.get("doi") or ty_key(r)) not in cache]
    print(f"Enriching {len(todo)} records without abstracts (cached lookups: {len(cache)})...")
    failures = 0
    for n, r in enumerate(todo, 1):
        key = r.get("doi") or ty_key(r)
        found = {"abstract": "", "doi": "", "year": ""}
        transient = False
        try:
            w = None
            if r.get("doi"):
                resp = s.get(f"https://api.openalex.org/works/doi:{r['doi']}", params=oa_params, timeout=30)
                transient |= resp.status_code == 429 or resp.status_code >= 500
                w = resp.json() if resp.status_code == 200 else None
            elif r.get("title"):
                resp = s.get("https://api.openalex.org/works",
                             params={**oa_params, "search": r["title"][:250], "per-page": 1}, timeout=30)
                transient |= resp.status_code == 429 or resp.status_code >= 500
                res = resp.json().get("results", []) if resp.status_code == 200 else []
                if res and norm_title(res[0].get("title") or "") == norm_title(r["title"]):
                    w = res[0]
            if w:
                inv = w.get("abstract_inverted_index") or {}
                if inv:
                    pos = sorted((p, word) for word, ps in inv.items() for p in ps)
                    found["abstract"] = " ".join(word for _, word in pos)
                found["doi"] = norm_doi(w.get("doi") or "")
                found["year"] = str(w.get("publication_year") or "")
            doi = r.get("doi") or found["doi"]
            if not found["abstract"] and doi:
                resp = s.get(f"https://api.crossref.org/works/{doi}", params=params, timeout=30)
                transient |= resp.status_code == 429 or resp.status_code >= 500
                if resp.status_code == 200:
                    ab = resp.json().get("message", {}).get("abstract", "")
                    found["abstract"] = " ".join(re.sub(r"<[^>]+>", " ", ab).split())
            if not transient or found["abstract"]:  # do not cache rate limits / server errors
                cache[key] = found
            if transient:
                time.sleep(2)
        except (requests.RequestException, ValueError) as e:  # network / bad JSON: uncached, retried next run
            failures += 1
            print(f"  {r.get('id')}: {type(e).__name__}", file=sys.stderr)
        if n % 50 == 0:
            cache_path.write_text(json.dumps(cache))
            print(f"  {n}/{len(todo)} checked")
        time.sleep(0.12)
    cache_path.write_text(json.dumps(cache))
    if failures:
        print(f"WARNING: {failures} lookups failed (network/server) - re-run --enrich to retry them.",
              file=sys.stderr)
    filled = 0
    for r in recs:
        c = cache.get(r.get("doi") or ty_key(r)) or {}
        if not r.get("abstract") and c.get("abstract"):
            r["abstract"] = c["abstract"]
            filled += 1
        r["doi"] = r.get("doi") or c.get("doi", "")
        r["year"] = r.get("year") or c.get("year", "")
    return filled


def apply_cache(recs: list[dict], cache_path: Path) -> None:
    if not cache_path.exists():
        return
    cache = json.loads(cache_path.read_text())
    for r in recs:
        c = cache.get(r.get("doi") or ty_key(r)) or {}
        for k in ("abstract", "doi", "year"):
            if not r.get(k) and c.get(k):
                r[k] = c[k]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--out", default="lit-review/corpus.csv")
    ap.add_argument("--enrich", action="store_true", help="fill missing abstracts online (OpenAlex, CrossRef)")
    ap.add_argument("--allow-drop", action="store_true",
                    help="write even if records with screening decisions would disappear from the corpus")
    a = ap.parse_args()

    out = Path(a.out)
    cache_path = out.with_name(out.name + ".enrich_cache.json")
    old_rows, old_cols = read_rows(out) if out.exists() else ([], [])
    recs, stats = dedupe(load_all(a.folders))
    reused = assign_ids(recs, old_rows)
    apply_cache(recs, cache_path)
    if a.enrich:
        stats["abstracts_filled"] = enrich(recs, cache_path)

    extra_cols = [c for c in old_cols if c not in BASE_COLS]
    for r in recs:
        prev = r.pop("_prev", None) or {}
        for c in BASE_COLS:  # never blank a field that was filled before
            if not r.get(c) and prev.get(c):
                r[c] = prev[c]
        for c in extra_cols:
            r[c] = prev.get(c, "")
    ids = [r["id"] for r in recs]
    assert len(ids) == len(set(ids)), "duplicate ids - please report"
    lost = [o for o in old_rows if o["id"] not in set(ids) and any((o.get(c) or "").strip() for c in extra_cols)]
    # records now recognised as duplicates of another record (e.g. after a better title match) are merged,
    # not lost: the surviving record keeps its own decisions
    now = {}
    for r in recs:
        for k in (("doi", r.get("doi")), ("pmid", r.get("pmid")), ("ty", ty_key(r))):
            if k[1] and k[1] != "|":
                now.setdefault(k, r["id"])
    merged = {}
    for o in lost:
        into = next((now[k] for k in (("doi", o.get("doi")), ("pmid", o.get("pmid")), ("ty", ty_key(o)))
                     if k[1] and k in now), None)
        if into:
            merged[o["id"]] = into
    if merged:
        print(f"{len(merged)} earlier record(s) are now merged as duplicates (their screening columns are dropped; "
              "the kept record's decisions stay):")
        for old_id, into in merged.items():
            o = next(x for x in old_rows if x["id"] == old_id)
            print(f"  {old_id} -> {into}  {o.get('title', '')[:70]}")
        lost = [o for o in lost if o["id"] not in merged]
    if lost and not a.allow_drop:
        sys.exit(f"Not written: {len(lost)} records that already have decisions or notes (e.g. "
                 f"{lost[0].get('title', '')[:60]!r}) are not in these export folders. Include all folders "
                 "used before (e.g. lit-review/manual), or add --allow-drop to remove them.")
    out.parent.mkdir(parents=True, exist_ok=True)
    write_rows(out, recs, BASE_COLS + extra_cols)

    with_ab = sum(1 for r in recs if r.get("abstract"))
    dbs: dict[str, int] = {}
    for r in recs:
        for d in (r.get("databases") or "").split("; "):
            if d:
                dbs[d] = dbs.get(d, 0) + 1
    print(f"\nLoaded {stats['loaded']} -> {stats['unique']} unique "
          f"(duplicates: DOI {stats['doi']}, PMID {stats['pmid']}, title+year {stats['title_year']}"
          f"; dropped without title: {stats['no_title']})")
    if old_rows:
        gone = len({o['id'] for o in old_rows} - set(ids))
        print(f"Ids kept from the previous corpus: {reused}; records no longer present: {gone}")
    print(f"Abstracts: {with_ab}/{len(recs)} ({100 * with_ab / max(len(recs), 1):.0f}%)")
    print("Records per database: " + ", ".join(f"{k} {v}" for k, v in sorted(dbs.items())))
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
