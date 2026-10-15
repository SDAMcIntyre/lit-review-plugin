#!/usr/bin/env python3
"""Citation chasing (backward + forward) from the shortlist via OpenAlex (run by the user).

Backward: all references of the seed papers; keeps works cited by at least --min-cites seeds.
Forward:  all works citing the seeds; keeps those matching the project's filter
          (lit-review/chase_filter.json) - citing works are usually far too many to screen.
Works already in the corpus (DOI, PMID or normalised title) are dropped. Results are written as
RIS into the exports folder, so the next build_corpus.py run merges them like any search.

Usage (from the project root):
    python3 lit-review/scripts/citation_chase.py
    python3 lit-review/scripts/citation_chase.py --min-cites 1 --direction backward
    python3 lit-review/scripts/citation_chase.py --no-filter        (keep every citing work)

Options:
    --shortlist lit-review/shortlist.csv   seeds
    --corpus    lit-review/corpus.csv      works already known (skipped)
    --min-cites 2                          backward: keep works cited by >= N seeds
    --filter    lit-review/chase_filter.json   forward filter (required unless --no-filter)
    --out       lit-review/exports         writes <prefix>_backward.ris, <prefix>_forward.ris,
    --prefix    C-chase                    <prefix>_log.md

chase_filter.json - a list of rules; a citing work is kept if its title/abstract matches ANY rule.
Same syntax as categories.json (categorise.py): any / all / none, terms case-insensitive,
* = any word ending, spaces match spaces or hyphens:
    [
      {"name": "Pacinian terms", "any": ["pacini*", "FA2", "FA II", "RA2", "RA II",
                                         "lamellated corpusc*", "herbst*", "paciniform"]},
      {"name": "vibration + context", "any": ["vibrat*", "vibrotactile", "flutter"],
       "all": [["pleasant*", "affective", "pain*", "therap*", "propriocep*", "interocept*"]]}
    ]

Uses EMAIL (and OPENALEX_API_KEY if set) from the project's key file; never prints them.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _deps  # noqa: E402
_deps.require("requests")
import requests  # noqa: E402
import _keys  # noqa: E402
from _csvio import read_rows  # noqa: E402
from build_corpus import norm_doi, norm_title  # noqa: E402 - same matching as the corpus
import _library as LIB  # noqa: E402
from prefilter import term_regex  # noqa: E402

API = "https://api.openalex.org/works"
S = requests.Session()
SEL = ("id,doi,title,publication_year,authorships,primary_location,type,abstract_inverted_index,"
       "ids,referenced_works,cited_by_count")
RIS_TYPE = {"book": "BOOK", "book-chapter": "CHAP", "dissertation": "THES", "dataset": "DATA"}


def params(extra: dict) -> dict:
    p = {"mailto": _keys.email() or None, "api_key": _keys.get("OPENALEX_API_KEY") or None}
    p.update(extra)
    return {k: v for k, v in p.items() if v}


def get(extra: dict, tries: int = 5) -> dict:
    for i in range(tries):
        r = S.get(API, params=params(extra), timeout=60, allow_redirects=False)
        if r.status_code in (429, 500, 502, 503, 504) and i < tries - 1:
            time.sleep(2 ** i * 2)
            continue
        if r.is_redirect:
            raise RuntimeError("OpenAlex answered with a redirect - not followed (the API key is in the URL)")
        r.raise_for_status()
        return r.json()
    raise RuntimeError("unreachable")


def abstract(w: dict) -> str:
    inv = w.get("abstract_inverted_index") or {}
    return " ".join(t for _, t in sorted((i, t) for t, ix in inv.items() for i in ix))


def short_id(oa_id: str) -> str:
    return oa_id.rsplit("/", 1)[-1]


def pmid_of(w: dict) -> str:
    return ((w.get("ids") or {}).get("pmid") or "").rsplit("/", 1)[-1]


def load_filter(path: Path):
    rules = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rules, list) or not rules:
        raise SystemExit(f"{path}: expected a non-empty list of rules (see --help)")

    def rx(terms):
        return re.compile("|".join(term_regex(t) for t in terms), re.I) if terms else None
    comp = []
    for r in rules:
        if not r.get("name") or not (r.get("any") or r.get("all")):
            raise SystemExit(f"{path}: every rule needs a name and 'any' or 'all' terms")
        comp.append((r["name"], rx(r.get("any")), [rx(g) for g in r.get("all", [])], rx(r.get("none"))))

    def match(text: str) -> str | None:
        for name, any_rx, all_rx, none_rx in comp:
            if any_rx and not any_rx.search(text):
                continue
            if any(g and not g.search(text) for g in all_rx):
                continue
            if none_rx and none_rx.search(text):
                continue
            return name
        return None
    return match


def fetch_ids(ids: list[str]) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        chunk = "|".join(short_id(x) for x in ids[i:i + 50])
        out += get({"filter": f"openalex_id:{chunk}", "per-page": 50, "select": SEL})["results"]
    return out


def resolve_seeds(rows: list[dict]) -> tuple[dict, list[str]]:
    seeds: dict[str, dict] = {}
    dois = sorted({norm_doi(r.get("doi")) for r in rows if norm_doi(r.get("doi"))
                   and not re.search(r"[|,]", norm_doi(r.get("doi")))})   # these characters break the filter
    for i in range(0, len(dois), 50):
        for w in get({"filter": f"doi:{'|'.join(dois[i:i + 50])}", "per-page": 50, "select": SEL})["results"]:
            seeds[w["id"]] = w
    found = {norm_doi(w.get("doi")) for w in seeds.values()}
    missing = []
    for r in rows:
        if norm_doi(r.get("doi")) in found:
            continue
        w = None
        if r.get("pmid"):
            res = get({"filter": f"pmid:{r['pmid']}", "select": SEL})["results"]
            w = res[0] if res else None
        if w is None and r.get("title"):
            for c in get({"search": r["title"][:200], "per-page": 3, "select": SEL})["results"]:
                if norm_title(c.get("title")) == norm_title(r["title"]):
                    w = c
                    break
        if w:
            seeds[w["id"]] = w
        else:
            missing.append(f"{r.get('id', '')} {r.get('title', '')[:90]}")
    return seeds, missing


def ris(w: dict, how: str) -> str:
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    fields = [("TY", RIS_TYPE.get(w.get("type"), "JOUR")), ("TI", w.get("title")),
              *[("AU", LIB.family_given(x["author"].get("display_name") or "")) for x in (w.get("authorships") or [])[:30]
                if x.get("author")],
              ("PY", w.get("publication_year")), ("T2", src), ("DO", norm_doi(w.get("doi"))),
              ("AB", abstract(w)), ("UR", w.get("id")), ("AN", pmid_of(w)),
              ("M3", w.get("type")),          # OpenAlex type: lets prefilter.py exclude editorials, errata ...
              ("DB", "OpenAlex citation chase"), ("N1", how)]
    lines = [f"{t}  - {' '.join(str(v).split())}" for t, v in fields if v not in (None, "")]
    return "\n".join(lines) + "\nER  - \n\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shortlist", default="lit-review/shortlist.csv")
    ap.add_argument("--corpus", default="lit-review/corpus.csv")
    ap.add_argument("--min-cites", type=int, default=2)
    ap.add_argument("--direction", choices=["both", "backward", "forward"], default="both")
    ap.add_argument("--filter", default="lit-review/chase_filter.json")
    ap.add_argument("--no-filter", action="store_true", help="forward: keep every citing work")
    ap.add_argument("--out", default="lit-review/exports")
    ap.add_argument("--prefix", default="C-chase")
    a = ap.parse_args()

    match = None
    if a.direction != "backward" and not a.no_filter:
        if not Path(a.filter).exists():
            sys.exit(f"No forward filter at {a.filter} - write one (see --help), or pass --no-filter, "
                     "or --direction backward.")
        match = load_filter(Path(a.filter))
    rows, _ = read_rows(a.shortlist)
    if not rows:
        sys.exit(f"{a.shortlist} has no records - nothing to chase from.")
    corpus, _ = read_rows(a.corpus)
    known_doi = {norm_doi(r.get("doi")) for r in corpus if norm_doi(r.get("doi"))}
    known_pmid = {r.get("pmid") for r in corpus if r.get("pmid")}
    known_t = {norm_title(r.get("title")) for r in corpus if norm_title(r.get("title"))}

    def known(w: dict) -> bool:
        return (bool(norm_doi(w.get("doi"))) and norm_doi(w.get("doi")) in known_doi) \
            or (bool(pmid_of(w)) and pmid_of(w) in known_pmid) or norm_title(w.get("title")) in known_t

    print("Keys:", _keys.load())
    log = [f"citation chase {datetime.now():%Y-%m-%d %H:%M}; seeds {a.shortlist}; direction {a.direction}; "
           f"min-cites {a.min_cites}; filter {'none' if a.no_filter or a.direction == 'backward' else a.filter}"]
    seeds, missing = resolve_seeds(rows)
    shared = len(rows) - len(missing) - len(seeds)
    log.append(f"seeds: {len(rows)} shortlist records -> {len(seeds)} OpenAlex works; {len(missing)} not found"
               + (f"; {shared} map to a work another record also maps to (duplicates in the shortlist?)"
                  if shared > 0 else ""))
    log += [f"  not found: {t}" for t in missing]
    print("\n".join(log[1:]))
    if not seeds:
        sys.exit("No seed paper was found in OpenAlex - check the shortlist's DOIs/titles; nothing written.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    if a.direction in ("both", "backward"):
        refs = Counter(r for w in seeds.values() for r in (w.get("referenced_works") or []))
        cand = [r for r, n in refs.items() if n >= a.min_cites and r not in seeds]
        back = [w for w in fetch_ids(cand) if not known(w)]
        back.sort(key=lambda w: -refs[w["id"]])
        (out / f"{a.prefix}_backward.ris").write_text(
            "".join(ris(w, f"backward: cited by {refs[w['id']]} seed papers") for w in back), encoding="utf-8")
        log.append(f"backward: {len(refs)} distinct references; {len(cand)} cited by >= {a.min_cites} seeds; "
                   f"{len(back)} new (not in corpus) -> {a.prefix}_backward.ris")
        print(log[-1])

    if a.direction in ("both", "forward"):
        seen, fwd, total, by_rule = set(), [], 0, Counter()
        ids = list(seeds)
        for i in range(0, len(ids), 50):
            chunk = "|".join(short_id(x) for x in ids[i:i + 50])
            cursor = "*"
            while cursor:
                d = get({"filter": f"cites:{chunk}", "per-page": 200, "cursor": cursor,
                         "select": SEL.replace(",referenced_works", "")})
                for w in d["results"]:
                    if w["id"] in seen or w["id"] in seeds:
                        continue
                    seen.add(w["id"])
                    total += 1
                    rule = match(f"{w.get('title') or ''} {abstract(w)}") if match else "no filter"
                    if not rule:
                        continue
                    by_rule[rule] += 1
                    if not known(w):
                        w["_rule"] = rule
                        fwd.append(w)
                cursor = d["meta"].get("next_cursor")
            print(f"  forward: seeds {i + 1}-{min(i + 50, len(ids))} done, {total} citing works so far")
        (out / f"{a.prefix}_forward.ris").write_text(
            "".join(ris(w, f"forward: cites a seed paper; filter rule: {w['_rule']}") for w in fwd), encoding="utf-8")
        log.append(f"forward: {total} distinct citing works; matched "
                   + (", ".join(f"{k} {v}" for k, v in by_rule.items()) or "nothing")
                   + f"; {len(fwd)} new (not in corpus) -> {a.prefix}_forward.ris")
        print(log[-1])

    (out / f"{a.prefix}_log.md").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"Log: {out / (a.prefix + '_log.md')}. Next: rebuild the corpus (build_corpus.py) to merge these.")


if __name__ == "__main__":
    main()
