#!/usr/bin/env python3
"""Rule-based pre-filter and keyword ordering for corpus.csv (offline, deterministic).

Applies transparent rules from lit-review/screening_rules.json BEFORE anyone reads a
record, so screening effort goes where it matters:

  - excludes on objective grounds (publication type, year range, title patterns such as
    errata/retractions, optionally missing abstract)
  - checks that required concepts appear in title/abstract/keywords (flag or exclude)
  - computes kw_score: how strongly each record matches the concept terms (title hits
    count double) - used to screen the most promising records first

Adds/overwrites columns: prefilter ("pass", "flag: ...", "exclude: ..."), kw_score,
concepts_hit. Never deletes rows - excluded records stay in the CSV with their reason.

Usage:
    python3 lit-review/scripts/prefilter.py lit-review/corpus.csv --rules lit-review/screening_rules.json --dry-run
    python3 lit-review/scripts/prefilter.py lit-review/corpus.csv --rules lit-review/screening_rules.json

Re-running is safe: category exclusions made with categorise.py are kept.

screening_rules.json example:
    {
      "year_from": 1990, "year_to": null,
      "exclude_types": ["editorial", "letter", "erratum", "comment", "retraction", "news"],
      "exclude_title_patterns": ["^retract", "\\\\berratum\\\\b", "corrigendum"],
      "require_abstract": false,
      "concepts": {
        "device": ["wearable*", "garment*", "textile*", "exoskelet*", "actuat*"],
        "touch":  ["touch*", "tactile", "vibrotactile", "massage*", "compression"],
        "pain":   ["pain*", "analges*", "nocicept*", "hyperalges*"]
      },
      "require_concepts": ["pain"],
      "concept_miss_action": "flag"
    }
Terms: case-insensitive; * = any word ending; "quoted phrases" allowed without quotes
(spaces match any whitespace/hyphen).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows, write_rows  # noqa: E402


def term_regex(term: str) -> str:
    t = term.strip().strip('"').lower()
    parts = [re.escape(p).replace(r"\*", r"\w*") for p in re.split(r"[\s\-]+", t) if p]
    return r"\b" + r"[\s\-]+".join(parts) + (r"" if t.endswith("*") else r"\b")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus")
    ap.add_argument("--rules", default="lit-review/screening_rules.json")
    ap.add_argument("--dry-run", action="store_true", help="report only, do not write")
    a = ap.parse_args()

    rules = json.loads(Path(a.rules).read_text(encoding="utf-8"))
    concepts = {name: re.compile("|".join(term_regex(t) for t in terms), re.I)
                for name, terms in (rules.get("concepts") or {}).items() if terms}
    required = [c for c in rules.get("require_concepts", []) if c in concepts]
    miss_action = rules.get("concept_miss_action", "flag")
    types = [t.lower() for t in rules.get("exclude_types", [])]
    tpats = [re.compile(p, re.I) for p in rules.get("exclude_title_patterns", [])]
    y0, y1 = rules.get("year_from"), rules.get("year_to")

    path = Path(a.corpus)
    rows, cols = read_rows(path)
    for c in ("prefilter", "kw_score", "concepts_hit"):
        if c not in cols:
            cols.append(c)

    counts: dict[str, int] = {}
    for r in rows:
        title = r.get("title", "") or ""
        body = " ".join([r.get("abstract", "") or "", r.get("keywords", "") or ""])
        reason, kind = "", "pass"
        yr = int(r["year"]) if (r.get("year") or "").isdigit() else None
        rtype = (r.get("type") or "").lower()
        if yr and y0 and yr < int(y0):
            kind, reason = "exclude", f"year < {y0}"
        elif yr and y1 and yr > int(y1):
            kind, reason = "exclude", f"year > {y1}"
        elif any(t in rtype for t in types):
            kind, reason = "exclude", f"type: {rtype[:40]}"
        elif any(p.search(title) for p in tpats):
            kind, reason = "exclude", "title pattern"
        elif rules.get("require_abstract") and not (r.get("abstract") or "").strip():
            kind, reason = "exclude", "no abstract"

        score, hit = 0, []
        for name, rx in concepts.items():
            if rx.search(title):
                score += 2
                hit.append(name)
            elif rx.search(body):
                score += 1
                hit.append(name)
        missing = [c for c in required if c not in hit]
        if kind == "pass" and missing:
            if not (r.get("abstract") or "").strip():
                kind, reason = "flag", f"no abstract; concept not in title: {', '.join(missing)}"
            else:
                kind, reason = miss_action, f"missing concept: {', '.join(missing)}"
        new = kind if kind == "pass" else f"{kind}: {reason}"
        if (r.get("prefilter") or "").startswith("exclude: category"):
            r["prefilter_before_category"] = new  # keep the user's category exclusion
            kind, reason = "exclude", "category (kept)"
        else:
            r["prefilter"] = new
        r["kw_score"] = str(score)
        r["concepts_hit"] = "; ".join(hit)
        key = kind if kind == "pass" else f"{kind}: {reason.split(':')[0]}"
        counts[key] = counts.get(key, 0) + 1

    n = len(rows)
    print(f"{n} records")
    for k, v in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  {k:40s} {v:6d}  ({100 * v / max(n, 1):.0f}%)")
    remaining = [r for r in rows if not r["prefilter"].startswith("exclude")]
    dist: dict[int, int] = {}
    for r in remaining:
        dist[int(r["kw_score"])] = dist.get(int(r["kw_score"]), 0) + 1
    print(f"\nTo screen after pre-filter: {len(remaining)}")
    print("  kw_score distribution: " + ", ".join(f"{k}: {v}" for k, v in sorted(dist.items(), reverse=True)))
    if not a.dry_run:
        if any(r.get("prefilter_before_category") for r in rows) and "prefilter_before_category" not in cols:
            cols.append("prefilter_before_category")
        write_rows(path, rows, cols)
        print(f"Written: {path}")


if __name__ == "__main__":
    main()
