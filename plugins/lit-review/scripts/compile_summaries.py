#!/usr/bin/env python3
"""Collect per-article summary files into an evidence table (CSV), an index and one combined file.

Each summary is lit-review/summaries/<id>.md starting with a front-matter block:

    ---
    id: r1a2b3c4
    citation: Smith et al. (2023) Journal of Pain
    relevance: 3
    study_type: RCT
    key_finding: VAS -1.8 vs sham at 4 weeks
    ---

Any front-matter keys become CSV columns, in the order first seen.

With --claims (claim_links.csv from claims.py) the index and the combined file are grouped
by claim: each article appears in full under the claim where its evidence is strongest,
with a pointer under its other claims. With --glossary, the shared explanations of
methods and terms (lit-review/glossary.md) open the combined file.

Usage:
    python3 lit-review/scripts/compile_summaries.py lit-review/summaries --csv lit-review/evidence_table.csv \\
        --index lit-review/summaries/INDEX.md --combined lit-review/summaries/ALL.md \\
        --glossary lit-review/glossary.md --claims lit-review/claim_links.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows  # noqa: E402


def split(path: Path) -> tuple[dict, str]:
    """(front matter, body) of a summary file."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, "\n".join(lines)
    d = {}
    for i, ln in enumerate(lines[1:], 1):
        if ln.strip() == "---":
            return d, "\n".join(lines[i + 1:]).strip()
        if ":" in ln:
            k, v = ln.split(":", 1)
            d[k.strip()] = v.strip().strip('"')
    raise ValueError(f"{path}: front matter has no closing '---'")


def demote(md: str, levels: int) -> str:
    return re.sub(r"^(#+)", lambda m: "#" * min(6, len(m.group(1)) + levels), md, flags=re.M)


def rel(r: dict) -> float:
    try:
        return -float(r.get("fulltext_score") or r.get("relevance") or 0)
    except ValueError:
        return 0.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--csv", default="lit-review/evidence_table.csv")
    ap.add_argument("--index", default="")
    ap.add_argument("--combined", default="", help="one Markdown file with the glossary and all summaries")
    ap.add_argument("--glossary", default="", help="lit-review/glossary.md (methods and terms)")
    ap.add_argument("--claims", default="", help="lit-review/claim_links.csv")
    ap.add_argument("--claims-def", default="lit-review/claims.json")
    a = ap.parse_args()

    rows, cols, bodies = [], [], {}
    for p in sorted(Path(a.folder).glob("*.md")):
        if p.name.upper() in ("INDEX.MD", "ALL.MD") or (a.combined and p.resolve() == Path(a.combined).resolve()):
            continue
        d, body = split(p)
        if not d:
            print(f"  {p.name}: no front matter - skipped", file=sys.stderr)
            continue
        d.setdefault("id", p.stem)
        if d["id"] in bodies:
            sys.exit(f"{p.name}: id {d['id']} is also used by another summary - each id once")
        d["file"] = p.name
        bodies[d["id"]] = body
        rows.append(d)
    if not rows:
        sys.exit(f"No summaries with front matter in {a.folder}.")

    claims, links = [], []
    if a.claims:
        links = read_rows(a.claims)[0]
        claims = json.loads(Path(a.claims_def).read_text(encoding="utf-8"))
    unknown = sorted({ln["claim"] for ln in links} - {c["id"] for c in claims})
    if unknown:
        sys.exit(f"claim_links.csv uses claim id(s) not in {a.claims_def}: {', '.join(unknown)} - "
                 "restore them or re-link those articles")
    by_art: dict[str, list[dict]] = {}
    for ln in links:
        by_art.setdefault(ln["id"], []).append(ln)
    order = {c["id"]: i for i, c in enumerate(claims)}
    for r in rows:
        ls = sorted(by_art.get(r["id"], []), key=lambda x: (-int(x["strength"]), order.get(x["claim"], 99)))
        if ls and not r.get("claims"):
            r["claims"] = "; ".join(f"{x['claim']} {x['direction']}" for x in ls)
        r["_primary"] = ls[0]["claim"] if ls else ""
    for r in rows:
        for k in r:
            if k not in cols and not k.startswith("_"):
                cols.append(k)
    rows.sort(key=rel)

    Path(a.csv).parent.mkdir(parents=True, exist_ok=True)
    with open(a.csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    def cell(r, k):
        return (r.get(k, "") or "").replace("|", "/")

    def label(r):
        return (cell(r, "citation") or r["id"]).replace("[", "(").replace("]", ")")

    groups = [(f"{c['id']}: {c['claim']}", c["id"], c) for c in claims]
    if not groups or any(not r["_primary"] for r in rows):
        groups.append(("Not linked to a claim" if groups else "", "", {}))

    if a.index:
        out = ["# Article summaries", ""]
        if a.glossary:
            link = Path(os.path.relpath(Path(a.glossary).resolve(), Path(a.index).resolve().parent)).as_posix()
            out += [f"Methods and terms used in these summaries: [glossary](<{link}>) "
                    "(also at the start of the combined file).", ""]
        for title, cid, c in groups:
            members = [r for r in rows if (cid in [x["claim"] for x in by_art.get(r["id"], [])]
                                           if cid else not r["_primary"])]
            if not members:
                continue
            if title:
                out += [f"## {title}", ""]
                if c.get("combined_strength"):
                    out += [f"Combined evidence: **{c['combined_strength']}**"
                            + (f" - {c['combined_note']}" if c.get("combined_note") else ""), ""]
            out += ["| Relevance | Article | Study type | Key finding |", "|---|---|---|---|"]
            for r in members:
                out.append(f"| {cell(r, 'fulltext_score') or cell(r, 'relevance')} | [{label(r)}](<{r['file']}>) | "
                           f"{cell(r, 'study_type')} | {cell(r, 'key_finding')} |")
            out.append("")
        Path(a.index).write_text("\n".join(out) + "\n", encoding="utf-8")

    if a.combined:
        out = [f"# Article summaries ({date.today().isoformat()})", ""]
        if a.glossary:
            g = Path(a.glossary)
            if not g.exists():
                sys.exit(f"--glossary {g} does not exist")
            out += ["## Methods and terms", "", demote(re.sub(r"^# .*\n", "", g.read_text(encoding="utf-8")), 1).strip(), ""]
        for title, cid, c in groups:
            primary = [r for r in rows if r["_primary"] == cid]
            others = [r for r in rows if cid and r["_primary"] != cid
                      and cid in [x["claim"] for x in by_art.get(r["id"], [])]]
            if not primary and not others:
                continue
            if title:
                out += [f"## {title}", ""]
                if c.get("combined_strength"):
                    out += [f"Combined evidence: **{c['combined_strength']}**"
                            + (f" - {c['combined_note']}" if c.get("combined_note") else ""), ""]
            for r in primary:
                out += [demote(bodies[r["id"]], 2), ""]
            for r in others:
                out += [f"- Also relevant here: {label(r)} - see {r['_primary']}.", ""]
        Path(a.combined).write_text("\n".join(out) + "\n", encoding="utf-8")

    print(f"{len(rows)} summaries -> {a.csv}" + (f", {a.index}" if a.index else "")
          + (f", {a.combined}" if a.combined else ""))


if __name__ == "__main__":
    main()
