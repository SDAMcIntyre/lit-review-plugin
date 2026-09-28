#!/usr/bin/env python3
"""Link articles to the claims they bear on, and rate contribution and strength (offline).

Files (in lit-review/):
  claims.json       the claims, drafted by Claude from the question and the papers, adjusted
                    by the user:  [{"id": "C1", "claim": "Vibration reduces acute pain in adults"}]
                    `rate` adds combined_strength / combined_note per claim.
  claim_links.csv   one row per (article, claim): direction, method, strength, contribution.

Usage (from the project root; C = python3 lit-review/scripts/claims.py):
    C apply  lit-review/rank_batches/claim_links_001.jsonl
    C rate   lit-review/rank_batches/claim_ratings.jsonl
    C table  --corpus lit-review/corpus.csv --out lit-review/claims_table.md
    C unlinked lit-review/shortlist.csv        shortlisted papers not linked to any claim

Link JSONL (one per article x claim):
    {"id": "r1a2b3c4", "claim": "C1", "direction": "supports", "method": "RCT",
     "strength": 3, "strength_note": "largest sham-controlled trial on this claim",
     "contribution": 2, "contribution_note": "first in older adults; otherwise repeats C1 trials"}
  direction:    supports | contradicts | mixed | context
  method:       short method family (e.g. RCT, lab psychophysics, field trial, physiological,
                qualitative, review) - distinct families on one claim show triangulation
  strength:     3 strong / 2 moderate / 1 weak - relative to the other articles on the SAME claim
  contribution: 3 unique / 2 some new / 1 duplicates stronger work - what this article adds
Rating JSONL (one per claim):
    {"claim": "C1", "combined_strength": "moderate", "note": "3 trials + lab + physiology agree"}
  combined_strength: strong | moderate | limited | conflicting | insufficient
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows, write_rows  # noqa: E402
import _library as LIB  # noqa: E402

CLAIMS = LIB.LIT_DIR / "claims.json"
LINKS = LIB.LIT_DIR / "claim_links.csv"
LINK_COLS = ["id", "claim", "direction", "method", "strength", "strength_note",
             "contribution", "contribution_note", "at"]
DIRECTIONS = {"supports", "contradicts", "mixed", "context"}
LEVELS = {"1", "2", "3"}
COMBINED = {"strong", "moderate", "limited", "conflicting", "insufficient"}


def load_claims() -> list[dict]:
    if not CLAIMS.exists():
        sys.exit(f"No {CLAIMS} - write the claims first (appraise-evidence skill).")
    claims = json.loads(CLAIMS.read_text(encoding="utf-8"))
    ids = [c.get("id") for c in claims]
    if not claims or not all(ids) or len(ids) != len(set(ids)):
        sys.exit(f"{CLAIMS}: every claim needs a unique id")
    return claims


def jsonl(path: str) -> list[tuple[int, dict]]:
    out = []
    for ln, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                out.append((ln, json.loads(line)))
            except json.JSONDecodeError:
                sys.exit(f"{path}:{ln} is not valid JSON")
    return out


def apply(a) -> None:
    claims = {c["id"] for c in load_claims()}
    links, _ = read_rows(LINKS) if LINKS.exists() else ([], [])
    idx = {(r["id"], r["claim"]): r for r in links}
    now = datetime.now().isoformat(timespec="seconds")
    bad = []
    n = 0
    for f in a.files:
        for ln, o in jsonl(f):
            o = {k: str(v).strip() if v is not None else "" for k, v in o.items()}
            o["direction"] = o.get("direction", "").lower()
            problems = []
            if o.get("claim") not in claims:
                problems.append(f"unknown claim {o.get('claim')!r}")
            if not o.get("id"):
                problems.append("no id")
            if o.get("direction") not in DIRECTIONS:
                problems.append(f"direction must be {'/'.join(sorted(DIRECTIONS))}")
            for k in ("strength", "contribution"):
                if o.get(k) not in LEVELS:
                    problems.append(f"{k} must be 1, 2 or 3")
            if problems:
                bad.append(f"{f}:{ln} " + "; ".join(problems))
                continue
            row = idx.setdefault((o["id"], o["claim"]), {})
            row.update({k: o.get(k, "") for k in LINK_COLS if k != "at"}, at=now)
            n += 1
    if bad:
        sys.exit("Nothing written - fix these lines first:\n  " + "\n  ".join(bad))
    write_rows(LINKS, sorted(idx.values(), key=lambda r: (r["claim"], r["id"])), LINK_COLS)
    print(f"Applied {n} links -> {LINKS} ({len(idx)} in total)")


def rate(a) -> None:
    claims = load_claims()
    by = {c["id"]: c for c in claims}
    for ln, o in jsonl(a.file):
        c = by.get(str(o.get("claim")))
        s = str(o.get("combined_strength", "")).lower()
        if c is None or s not in COMBINED:
            sys.exit(f"{a.file}:{ln} needs a known claim and combined_strength in {'/'.join(sorted(COMBINED))}")
        c["combined_strength"], c["combined_note"] = s, str(o.get("note", ""))
    CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Rated {len(jsonl(a.file))} claim(s) in {CLAIMS}")


def table(a) -> None:
    claims = load_claims()
    links, _ = read_rows(LINKS) if LINKS.exists() else ([], [])
    titles = {}
    if a.corpus:
        titles = {r["id"]: f"{(r.get('authors') or '').split(';')[0].split(',')[0].strip()} "
                           f"{r.get('year', '')} - {r.get('title', '')[:90]}" for r in read_rows(a.corpus)[0]}
    out = ["# Claims and evidence", "",
           "Strength and contribution: 3 high, 2 medium, 1 low - strength is relative to the other "
           "articles on the same claim.", ""]
    for c in claims:
        rs = sorted([r for r in links if r["claim"] == c["id"]],
                    key=lambda r: (-int(r["strength"]), -int(r["contribution"])))
        dirs = {d: sum(1 for r in rs if r["direction"] == d) for d in ("supports", "contradicts", "mixed", "context")}
        methods = sorted({r["method"] for r in rs if r["method"]})
        out += [f"## {c['id']}: {c['claim']}", "",
                f"**Combined evidence: {c.get('combined_strength', 'not rated yet')}**"
                + (f" - {c['combined_note']}" if c.get("combined_note") else ""), "",
                f"{len(rs)} articles: " + ", ".join(f"{v} {k}" for k, v in dirs.items() if v)
                + f". Method families ({len(methods)}): {', '.join(methods) or '-'}.", ""]
        if rs:
            out += ["| Article | Direction | Method | Strength | Contribution | Notes |", "|---|---|---|---|---|---|"]
            for r in rs:
                note = "; ".join(x for x in (r["strength_note"], r["contribution_note"]) if x).replace("|", "/")
                out.append(f"| {titles.get(r['id'], r['id']).replace('|', '/')} ({r['id']}) | {r['direction']} | "
                           f"{r['method']} | {r['strength']} | {r['contribution']} | {note} |")
            out.append("")
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"{len(claims)} claims, {len(links)} links -> {a.out}")
    else:
        print(text)


def unlinked(a) -> None:
    links, _ = read_rows(LINKS) if LINKS.exists() else ([], [])
    linked = {r["id"] for r in links}
    rows = [r for r in read_rows(a.csv)[0] if r["id"] not in linked]
    for r in rows:
        print(f"  [{r['id']}] {r.get('title', '')[:90]} (full-text score {r.get('fulltext_score') or '-'})")
    print(f"{len(rows)} article(s) in {a.csv} not linked to any claim.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("apply")
    s.add_argument("files", nargs="+")
    s = sub.add_parser("rate")
    s.add_argument("file")
    s = sub.add_parser("table")
    s.add_argument("--corpus", default="lit-review/corpus.csv")
    s.add_argument("--out", default="lit-review/claims_table.md")
    s = sub.add_parser("unlinked")
    s.add_argument("csv")
    a = ap.parse_args()
    {"apply": apply, "rate": rate, "table": table, "unlinked": unlinked}[a.cmd](a)


if __name__ == "__main__":
    main()
