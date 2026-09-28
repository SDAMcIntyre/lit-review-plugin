#!/usr/bin/env python3
"""Broad categories for a corpus or shortlist, so whole groups can be kept or excluded.

Two ways to assign categories:
  rules   (large corpora)  - Claude proposes categories from a random sample of titles and
                             writes keyword rules; the script assigns every record.
  labels  (small sets)     - Claude reads each record and writes a JSONL label per record.

Then `table` shows each category's size, how relevant screened records in it were, the
screening effort it represents, and example titles; `exclude` removes chosen categories
from screening/shortlisting (records stay in the CSV with the reason; `--undo` reverts).

Usage:
  (from the project root; C = python3 lit-review/scripts/categorise.py)
    C assign   lit-review/corpus.csv --rules lit-review/categories.json
    C label    lit-review/corpus.csv lit-review/rank_batches/categories.jsonl
    C sample   lit-review/corpus.csv --per 20 --out lit-review/rank_batches
    C table    lit-review/corpus.csv [--only lit-review/shortlist.csv] [--examples 3]
    C exclude  lit-review/corpus.csv --categories "Animal models" "Drug trials"
    C exclude  lit-review/corpus.csv --categories "Drug trials" --undo

categories.json - ordered list; a record gets the FIRST category it matches (so put
specific categories before broad ones); every match is also listed in categories_all:
    [
      {"name": "Animal models", "any": ["rat", "rats", "mice", "mouse", "murine", "rodent*"],
       "none": ["human*", "patient*"]},
      {"name": "Drug trials", "any": ["opioid*", "analgesic drug*", "placebo-controlled"]},
      {"name": "Haptics / VR interfaces", "any": ["haptic*", "virtual reality", "VR"],
       "all": [["interface*", "display*", "device*"]]}
    ]
  any  - at least one of these terms;  all - list of term groups, each must match;
  none - none of these terms;  fields - optional, default ["title", "abstract", "keywords"].
Terms follow the prefilter.py syntax (case-insensitive, * = any word ending).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prefilter import term_regex  # noqa: E402
from _csvio import read_rows, write_rows  # noqa: E402

TITLE_BATCH, FULL_BATCH = 150, 40


def read(path):
    return read_rows(path)


def write(path, rows, cols):
    write_rows(path, rows, cols)


def rx(terms):
    return re.compile("|".join(term_regex(t) for t in terms), re.I) if terms else None


def ensure(cols, *names):
    for n in names:
        if n not in cols:
            cols.append(n)


def assign(a):
    path = Path(a.corpus)
    rows, cols = read(path)
    cats = json.loads(Path(a.rules).read_text(encoding="utf-8"))
    comp = []
    for c in cats:
        comp.append((c["name"], rx(c.get("any")), [rx(g) for g in c.get("all", [])], rx(c.get("none")),
                     c.get("fields", ["title", "abstract", "keywords"])))
    ensure(cols, "category", "categories_all", "category_by")
    counts: dict[str, int] = {}
    for r in rows:
        if r.get("category_by") == "label" and not a.overwrite_labels:
            counts[r["category"]] = counts.get(r["category"], 0) + 1
            continue
        hits = []
        for name, any_rx, all_rx, none_rx, fields in comp:
            text = " ".join(r.get(f, "") or "" for f in fields)
            if any_rx and not any_rx.search(text):
                continue
            if any(g and not g.search(text) for g in all_rx):
                continue
            if none_rx and none_rx.search(text):
                continue
            hits.append(name)
        r["category"] = hits[0] if hits else "Uncategorised"
        r["categories_all"] = "; ".join(hits)
        r["category_by"] = "rules"
        counts[r["category"]] = counts.get(r["category"], 0) + 1
    write(path, rows, cols)
    print(f"Assigned categories to {len(rows)} records:")
    for k, v in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  {k:40s} {v:6d}")
    unc = counts.get("Uncategorised", 0)
    if unc > 0.25 * len(rows):
        print(f"\n{unc} records ({100 * unc / len(rows):.0f}%) are uncategorised - "
              "sample their titles and add or widen categories.")


def label(a):
    path = Path(a.corpus)
    rows, cols = read(path)
    ensure(cols, "category", "categories_all", "category_by")
    idx = {r["id"]: r for r in rows}
    n = 0
    for f in a.labels:
        for line in Path(f).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            o = json.loads(line)
            r = idx.get(str(o.get("id")))
            if r is None:
                print(f"  unknown id {o.get('id')} - skipped", file=sys.stderr)
                continue
            r["category"] = o.get("category", "Uncategorised")
            r["categories_all"] = "; ".join(dict.fromkeys([r["category"], *o.get("also", [])]))
            r["category_by"] = "label"
            n += 1
    write(path, rows, cols)
    print(f"Labelled {n} records.")


def sample(a):
    """Unscreened records per category, for a quick title screen that estimates relevance."""
    rows, _ = read(Path(a.corpus))
    rnd = random.Random(a.seed)
    groups: dict[str, list] = {}
    for r in rows:
        if (r.get("prefilter") or "").startswith("exclude"):
            continue
        if (r.get("title_screen") or r.get("score") or "").strip():
            continue
        groups.setdefault(r.get("category") or "Uncategorised", []).append(r)
    pick = []
    for g, rs in groups.items():
        pick += rnd.sample(rs, min(a.per, len(rs)))
    rnd.shuffle(pick)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / "category_sample_title_batch.txt"
    f.write_text("\n".join(f"[{r['id']}] {r.get('title', '')} ({r.get('year', '')})" for r in pick) + "\n",
                 encoding="utf-8")
    print(f"{len(pick)} titles ({a.per} per category) -> {f}. Title-screen them and apply with "
          f"rank_helper.py apply --stage title; they count as screened.")


def table(a):
    rows, _ = read(Path(a.corpus))
    if a.only:
        keep_ids = {r["id"] for r in read(Path(a.only))[0]}
        rows = [r for r in rows if r["id"] in keep_ids]
    rnd = random.Random(a.seed)
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r.get("category") or "Uncategorised", []).append(r)
    total = len(rows)
    print(f"{'category':34s} {'records':>7s} {'share':>6s} {'excluded':>8s} {'screened':>8s} "
          f"{'relevant':>9s} {'effort if kept':>15s}")
    for g, rs in sorted(groups.items(), key=lambda x: -len(x[1])):
        exc = sum(1 for r in rs if (r.get("prefilter") or "").startswith("exclude"))
        live = [r for r in rs if not (r.get("prefilter") or "").startswith("exclude")]
        full = [r for r in live if (r.get("score") or "") in ("1", "2", "3")]
        title = [r for r in live if (r.get("title_screen") or "") in ("keep", "maybe", "drop")]
        if full:
            rel = sum(1 for r in full if r["score"] == "3")
            relcol = f"{rel}/{len(full)} core"
            scr = len(full)
        elif title:
            rel = sum(1 for r in title if r["title_screen"] in ("keep", "maybe"))
            relcol = f"{rel}/{len(title)} kept"
            scr = len(title)
        else:
            relcol, scr = "-", 0
        todo = len([r for r in live if not (r.get("score") or r.get("title_screen"))])
        effort = f"~{-(-todo // TITLE_BATCH)} T / {-(-todo // FULL_BATCH)} A" if todo else "done"
        print(f"{g[:34]:34s} {len(rs):7d} {100 * len(rs) / max(total, 1):5.0f}% {exc:8d} {scr:8d} "
              f"{relcol:>9s} {effort:>15s}")
        if a.examples:
            ex = rnd.sample(live or rs, min(a.examples, len(live or rs)))
            for r in ex:
                print(f"      e.g. {r.get('title', '')[:95]}")
    print(f"\n{total} records. Effort = remaining batches if the category is kept: "
          f"T = title batches ({TITLE_BATCH}), A = abstract batches ({FULL_BATCH}).")


def exclude(a):
    path = Path(a.corpus)
    rows, cols = read(path)
    ensure(cols, "prefilter", "prefilter_before_category")
    names = set(a.categories)
    n = 0
    for r in rows:
        if (r.get("category") or "Uncategorised") not in names:
            continue
        if a.undo:
            if (r.get("prefilter") or "").startswith("exclude: category"):
                r["prefilter"] = r.get("prefilter_before_category") or "pass"
                r["prefilter_before_category"] = ""
                n += 1
        elif not (r.get("prefilter") or "").startswith("exclude"):
            r["prefilter_before_category"] = r.get("prefilter") or ""
            r["prefilter"] = f"exclude: category {r.get('category')}" + (f" ({a.note})" if a.note else "")
            n += 1
    write(path, rows, cols)
    print(f"{'Restored' if a.undo else 'Excluded'} {n} records in: {', '.join(sorted(names))}. "
          f"Re-run rank_helper.py top to refresh a shortlist.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("assign"); s.add_argument("corpus"); s.add_argument("--rules", required=True)
    s.add_argument("--overwrite-labels", action="store_true")
    s = sub.add_parser("label"); s.add_argument("corpus"); s.add_argument("labels", nargs="+")
    s = sub.add_parser("sample"); s.add_argument("corpus"); s.add_argument("--per", type=int, default=20)
    s.add_argument("--seed", type=int, default=3); s.add_argument("--out", default="lit-review/rank_batches")
    s = sub.add_parser("table"); s.add_argument("corpus"); s.add_argument("--only")
    s.add_argument("--examples", type=int, default=3); s.add_argument("--seed", type=int, default=5)
    s = sub.add_parser("exclude"); s.add_argument("corpus"); s.add_argument("--categories", nargs="+", required=True)
    s.add_argument("--note", default=""); s.add_argument("--undo", action="store_true")
    a = ap.parse_args()
    {"assign": assign, "label": label, "sample": sample, "table": table, "exclude": exclude}[a.cmd](a)


if __name__ == "__main__":
    main()
