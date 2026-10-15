#!/usr/bin/env python3
"""Helper for conversational relevance ranking of corpus.csv (no LLM API used).

Claude (or subagents) read batches produced by `export`, score them, write JSONL
files of scores, and merge them back with `apply`. Everything is resumable:
`export` only emits records with no value yet in the score column.

Usage (from the project root; R = python3 lit-review/scripts/rank_helper.py):
    R export corpus.csv --stage title --batch-size 150
    R export corpus.csv --stage full --batch-size 40 --only-title-keep --limit 400
    R apply  corpus.csv rank_batches/scores_full_001.jsonl
    R yield  corpus.csv                 # yield per batch -> stopping decisions
    R stats  corpus.csv
    R effort corpus.csv                 # remaining work in batches / sessions
    R qc-export  corpus.csv --n 40      # blind re-screen sample
    R qc-compare corpus.csv rank_batches/scores_qc.jsonl
    R by-source corpus.csv --stage title   # precision per query (samples)
    R stop   corpus.csv --reason "stopping rule met after batch 12"
    R top    corpus.csv --min-score 3 --max-n 120 --out shortlist.csv
    R export corpus.csv --stage fulltext --only shortlist.csv --text-dir text --batch-size 5
    R top    corpus.csv --score-col fulltext_score --min-score 2 --only shortlist.csv --out shortlist.csv
    R mark   corpus.csv --ids r1a2b3c4,r5e6f7a8 --format abstract-only --also shortlist.csv

Score JSONL (one object per line):
    {"id": "r1a2b3c4", "score": 3, "reason": "RCT of vibrotactile wearable for chronic LBP", "topic": "A"}
    {"id": "r1a2b3c4", "decision": "keep", "reason": "wearable + pain"}      (title stage)
    {"id": "r1a2b3c4", "score": 2, "reason": "...", "format": "abstract-only"}
        optional "format": "abstract-only" for a conference/meeting abstract (journal supplement,
        page "S95", no DOI) - stored in record_format, so the PDF step does not chase a full paper

Stages:
  title    -> title_screen / title_reason   (keep | maybe | drop)
  full     -> score / reason / topic        (3 core | 2 supporting | 1 tangential)
  priority -> priority / priority_reason    (1-3, second pass within score-3 records;
              JSONL key "priority"; then `top --sort-by priority --max-n N`)
  fulltext -> fulltext_score / fulltext_reason / fulltext_change   (1-3 after reading the
              full text; JSONL key "score"; the abstract score is kept, and fulltext_change
              records the difference, e.g. "+1", "-2", "=")

Ordering: if the corpus has a kw_score column (prefilter.py), export serves the
highest-scoring records first, so relevant papers surface early and a stopping rule
can be applied. Records whose prefilter starts with "exclude" are skipped.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows, write_rows  # noqa: E402

ALLOWED = {"title": {"keep", "maybe", "drop"}, "full": {"1", "2", "3"}, "priority": {"1", "2", "3"},
           "fulltext": {"1", "2", "3"}}
FORMATS = {"abstract-only", "full"}
HIGH = {"full": {"3"}, "title": {"keep"}, "priority": {"3"}, "fulltext": {"3"}}
MID = {"full": {"2"}, "title": {"maybe"}, "priority": {"2"}, "fulltext": {"2"}}

STAGES = {
    "title": ("title_screen", "title_reason", None),
    "full": ("score", "reason", "topic"),
    "priority": ("priority", "priority_reason", None),
    "fulltext": ("fulltext_score", "fulltext_reason", None),
}


def read(path) -> tuple[list[dict], list[str]]:
    return read_rows(path)


def write(path, rows: list[dict], cols: list[str]) -> None:
    write_rows(path, rows, cols)


def num(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def eligible(r: dict, include_excluded: bool) -> bool:
    return include_excluded or not (r.get("prefilter") or "").startswith("exclude")


def full_candidate(r: dict, only_keep: bool, include_excluded: bool = False) -> bool:
    """Unscored, eligible, not dropped or stopped at title stage (and, with only_keep, kept/maybe'd there)."""
    if (r.get("score") or "").strip() or not eligible(r, include_excluded):
        return False
    ts = (r.get("title_screen") or "").lower()
    if ts in ("drop", "stopped"):
        return False
    return ts in ("keep", "maybe") if only_keep else True


def only_ids(path: str | None) -> set[str] | None:
    return {r["id"] for r in read(Path(path))[0]} if path else None


def fmt(r: dict, stage: str, max_abstract: int, text_dir: Path | None = None) -> str:
    if stage == "title":
        return f"[{r['id']}] {r.get('title', '')} ({r.get('year', '')})"
    if stage == "fulltext":
        t = text_dir / f"{r['id']}.txt" if text_dir else None
        where = (f"{t} ({len(t.read_text(encoding='utf-8').split()):,} words)" if t and t.is_file()
                 else "NO FULL TEXT - score from the abstract and say so in the reason")
        return (f"[{r['id']}] {r.get('title', '')} ({r.get('year', '')})\n"
                f"  abstract score {r.get('score', '-')} - {r.get('reason', '')}\n"
                f"  full text: {where}")
    if stage == "priority" and r.get("reason"):
        extra = f"\n  first-pass: score {r.get('score')} - {r.get('reason')}"
    else:
        extra = ""
    ab = " ".join((r.get("abstract") or "(no abstract)").split())
    if len(ab) > max_abstract:
        ab = ab[:max_abstract] + " ..."
    return (f"[{r['id']}] {r.get('title', '')}\n"
            f"  {r.get('year', '')} | {r.get('journal', '')} | {r.get('type', '')}"
            f"{'' if r.get('doi') else ' | no DOI'}\n"
            f"  {ab}{extra}")


def export(a) -> None:
    rows, cols = read(Path(a.corpus))
    col = STAGES[a.stage][0]
    if a.stage == "full":
        todo = [r for r in rows if full_candidate(r, a.only_title_keep, a.include_excluded)]
        if a.only_title_keep:
            waiting = sum(1 for r in rows if full_candidate(r, False) and not (r.get("title_screen") or "").strip())
            if waiting:
                print(f"Note: {waiting} eligible records have no title decision yet and are not exported "
                      f"(finish the title stage, or drop --only-title-keep).")
    else:
        todo = [r for r in rows if not (r.get(col) or "").strip() and eligible(r, a.include_excluded)]
    if a.stage == "priority":
        todo = [r for r in todo if (r.get("score") or "") in a.priority_scores]
    keep = only_ids(a.only)
    if a.stage == "fulltext" and keep is None:
        sys.exit("--stage fulltext needs --only <shortlist.csv> (the papers whose full text is read)")
    if keep is not None:
        todo = [r for r in todo if r["id"] in keep]
    if "kw_score" in cols and a.order == "kw":
        todo.sort(key=lambda r: -num(r.get("kw_score")))
    elif a.order == "random":
        random.Random(a.seed).shuffle(todo)
    total_todo = len(todo)
    if a.limit:
        todo = todo[:a.limit]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    prefix = a.prefix or a.stage
    text_dir = Path(a.text_dir)
    for old in out.glob(f"{prefix}_batch_*.txt"):
        old.unlink()
    nb = 0
    for i in range(0, len(todo), a.batch_size):
        nb += 1
        chunk = todo[i:i + a.batch_size]
        (out / f"{prefix}_batch_{nb:03d}.txt").write_text(
            "\n\n".join(fmt(r, a.stage, a.max_abstract, text_dir) for r in chunk) + "\n", encoding="utf-8")
    done = sum(1 for r in rows if (r.get(col) or "").strip())
    words = sum(len(fmt(r, a.stage, a.max_abstract, text_dir).split()) for r in todo)
    if a.stage == "fulltext":
        words += sum(len((text_dir / f"{r['id']}.txt").read_text(encoding="utf-8").split())
                     for r in todo if (text_dir / f"{r['id']}.txt").is_file())
    print(f"{a.stage}: {total_todo} unscored eligible records; exported {len(todo)} in {nb} batch file(s) "
          f"to {out} ({prefix}_batch_001.txt ...). Already scored: {done}.")
    print(f"Approx. reading volume of this export: {words:,} words.")


def apply(a) -> None:
    path = Path(a.corpus)
    rows, cols = read(path)
    col, rcol, tcol = STAGES[a.stage]
    for c in (col, rcol, tcol, f"{col}_at", f"{col}_batch", f"{col}_by",
              "fulltext_change" if a.stage == "fulltext" else None):
        if c and c not in cols:
            cols.append(c)
    idx = {r["id"]: r for r in rows}
    n = bad = 0
    now = datetime.now().isoformat(timespec="seconds")
    for f in a.scores:
        label = Path(f).stem
        for ln, line in enumerate(Path(f).read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                print(f"  {f}:{ln} not valid JSON - skipped", file=sys.stderr)
                bad += 1
                continue
            r = idx.get(str(o.get("id")))
            if r is None:
                print(f"  {f}:{ln} unknown id {o.get('id')} - skipped", file=sys.stderr)
                bad += 1
                continue
            val = str(o.get("score", o.get("decision", o.get("priority", "")))).strip().lower()
            if val not in ALLOWED[a.stage]:
                print(f"  {f}:{ln} value '{val}' is not valid for --stage {a.stage} "
                      f"({'/'.join(sorted(ALLOWED[a.stage]))}) - skipped", file=sys.stderr)
                bad += 1
                continue
            if o.get("format") is not None:
                fmt_ = str(o["format"]).strip().lower()
                if fmt_ not in FORMATS:
                    print(f"  {f}:{ln} format '{fmt_}' is not one of {'/'.join(sorted(FORMATS))} - skipped",
                          file=sys.stderr)
                    bad += 1
                    continue
                if "record_format" not in cols:
                    cols.append("record_format")
                r["record_format"] = fmt_
            r[col] = val
            r[rcol] = o.get("reason", "")
            if tcol and o.get("topic") is not None:
                r[tcol] = str(o["topic"])
            r[f"{col}_at"] = now
            r[f"{col}_batch"] = label
            r[f"{col}_by"] = a.by
            if a.stage == "fulltext":
                d = int(val) - int(num(r.get("score"), int(val)))
                r["fulltext_change"] = f"{d:+d}" if d else "="
            n += 1
    write(path, rows, cols)
    print(f"Applied {n} decisions to {path}" + (f" ({bad} lines skipped)" if bad else ""))
    if bad and not n:
        sys.exit("Nothing applied - check the --stage and the JSONL keys.")
    if bad:
        sys.exit(f"{bad} line(s) skipped - fix them and apply that file again (valid lines were applied).")


def yield_(a) -> None:
    rows, _ = read(Path(a.corpus))
    col, _, _ = STAGES[a.stage]
    scored = [r for r in rows if (r.get(col) or "").strip() not in ("", "stopped")]
    if not scored:
        print("Nothing scored yet.")
        return
    # a batch = one file applied at one time (file numbers restart after each re-export)
    batches: dict[str, list[dict]] = {}
    for r in scored:
        key = f"{r.get(f'{col}_batch') or '(unlabelled)'} @{(r.get(f'{col}_at') or '')[5:19]}"
        batches.setdefault(key, []).append(r)
    order = sorted(batches, key=lambda b: (min(r.get(f"{col}_at", "") for r in batches[b]), b))
    hi, mid = HIGH[a.stage], MID[a.stage]
    print(f"{'batch':45s} {'n':>5s} {'high':>5s} {'mid':>5s} {'high%':>6s}  kw_score range")
    for b in order:
        rs = batches[b]
        h = sum(1 for r in rs if r[col] in hi)
        m = sum(1 for r in rs if r[col] in mid)
        kws = [num(r.get("kw_score"), -1) for r in rs if r.get("kw_score") not in (None, "")]
        kwr = f"{min(kws):.0f}-{max(kws):.0f}" if kws else "-"
        print(f"{b[:45]:45s} {len(rs):5d} {h:5d} {m:5d} {100 * h / len(rs):5.0f}%  {kwr}")
    tail = [r for b in order[-a.last:] for r in batches[b]]
    th = sum(1 for r in tail if r[col] in hi)
    tm = sum(1 for r in tail if r[col] in mid)
    if a.stage == "full":
        left = [r for r in rows if full_candidate(r, False)]
    else:
        left = [r for r in rows if not (r.get(col) or "").strip() and eligible(r, False)]
    print(f"\nLast {min(a.last, len(order))} batch(es): {len(tail)} records, {th} high, {tm} mid.")
    print(f"Still unscored (eligible): {len(left)}")
    if left and "kw_score" in rows[0]:
        top_left = max(num(r.get("kw_score")) for r in left)
        print(f"Highest kw_score among unscored: {top_left:.0f}")
    if th == 0 and len(tail) >= a.min_records:
        print("STOPPING RULE MET: no high-relevance records in the last batches. "
              "Propose stopping to the user (they decide).")


def stats(a) -> None:
    rows, _ = read(Path(a.corpus))
    if any(r.get("prefilter") for r in rows):
        pf: dict[str, int] = {}
        for r in rows:
            k = (r.get("prefilter") or "(none)").split(":")[0]
            pf[k] = pf.get(k, 0) + 1
        print("prefilter: " + ", ".join(f"{k}: {v}" for k, v in sorted(pf.items())))
    for stage, (col, _, tcol) in STAGES.items():
        pool = [r for r in rows if eligible(r, False)]
        if stage == "priority":
            pool = [r for r in pool if (r.get("score") or "") == "3"]
        elif stage == "fulltext":
            pool = [r for r in pool if (r.get(col) or "").strip()]
        elif stage == "full":
            pool = [r for r in pool if (r.get("title_screen") or "").lower() != "drop"]
        vals = [(r.get(col) or "").strip() for r in pool]
        if not any(vals):
            continue
        dist: dict[str, int] = {}
        for v in vals:
            dist[v or "(unscored)"] = dist.get(v or "(unscored)", 0) + 1
        print(f"{stage:5s} [{col}]: " + ", ".join(f"{k}: {v}" for k, v in sorted(dist.items())))
        if stage == "fulltext":
            ch: dict[str, int] = {}
            for r in pool:
                ch[r.get("fulltext_change") or "?"] = ch.get(r.get("fulltext_change") or "?", 0) + 1
            print("      change vs abstract score: " + ", ".join(f"{k}: {v}" for k, v in sorted(ch.items())))
        if tcol:
            tdist: dict[str, int] = {}
            for r in rows:
                if (r.get(col) or "").strip() and r.get(col) != "stopped":
                    t = r.get(tcol) or "-"
                    tdist[t] = tdist.get(t, 0) + 1
            if len(tdist) > 1:
                print("      by topic: " + ", ".join(f"{k}: {v}" for k, v in sorted(tdist.items())))
    print(f"total records: {len(rows)}")


def qc_export(a) -> None:
    rows, _ = read(Path(a.corpus))
    col = STAGES[a.stage][0]
    scored = [r for r in rows if (r.get(col) or "").strip() not in ("", "stopped")
              and (r.get(f"{col}_by") or "") != "qc"]
    rnd = random.Random(a.seed)
    # stratify: over-sample the rarer high scores so agreement on them is measurable
    by_val: dict[str, list[dict]] = {}
    for r in scored:
        by_val.setdefault(r[col], []).append(r)
    per = max(1, a.n // max(len(by_val), 1))
    pick = []
    for v, rs in by_val.items():
        pick += rnd.sample(rs, min(per, len(rs)))
    rnd.shuffle(pick)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"qc_{a.stage}_batch.txt"
    f.write_text("\n\n".join(fmt(r, a.stage, a.max_abstract, Path(a.text_dir)) for r in pick) + "\n",
                 encoding="utf-8")
    print(f"{len(pick)} records (scores hidden) -> {f}. Re-screen blind, write JSONL, then qc-compare.")


def qc_compare(a) -> None:
    rows, _ = read(Path(a.corpus))
    col, rcol, _ = STAGES[a.stage]
    idx = {r["id"]: r for r in rows}
    pairs = []
    for line in Path(a.scores).read_text(encoding="utf-8").splitlines():
        if line.strip():
            o = json.loads(line)
            r = idx.get(str(o.get("id")))
            if r and (r.get(col) or "").strip():
                pairs.append((r[col], str(o.get("score", o.get("decision", o.get("priority", "")))).strip().lower(),
                              r, o))
    if not pairs:
        sys.exit("No comparable records.")
    agree = sum(1 for x, y, _, _ in pairs if x == y)
    cats = sorted({x for x, _, _, _ in pairs} | {y for _, y, _, _ in pairs})
    n = len(pairs)
    pe = sum((sum(1 for x, _, _, _ in pairs if x == c) / n) * (sum(1 for _, y, _, _ in pairs if y == c) / n)
             for c in cats)
    po = agree / n
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    print(f"QC: {n} records, agreement {100 * po:.0f}%, Cohen's kappa {kappa:.2f}")
    print("     (sample is stratified by score, so these figures are indicative, not population estimates)")
    if a.stage in ("full", "priority", "fulltext"):
        near = sum(1 for x, y, _, _ in pairs if abs(num(x) - num(y)) <= 1)
        print(f"     within one point: {100 * near / n:.0f}%")
    print("Disagreements:")
    for x, y, r, o in pairs:
        if x != y:
            print(f"  [{r['id']}] original {x} vs QC {y} - {r.get('title', '')[:80]}\n"
                  f"      original: {r.get(rcol, '')}\n      qc:       {o.get('reason', '')}")
    if kappa < 0.6:
        print("\nAgreement is low (kappa < 0.6): recalibrate the rubric with the user before continuing.")


def effort(a) -> None:
    """Translate what is left into batches and rough sessions (for gate check-ins)."""
    rows, _ = read(Path(a.corpus))
    live = [r for r in rows if eligible(r, False)]
    no_title = [r for r in live if not (r.get("title_screen") or "").strip() and not (r.get("score") or "").strip()]
    to_full = [r for r in rows if full_candidate(r, False)]
    excluded = len(rows) - len(live)
    stopped = sum(1 for r in live if (r.get("score") or "") == "stopped")
    tb, fb = -(-len(no_title) // 150), -(-len(to_full) // 40)
    print(f"records: {len(rows)}  excluded: {excluded}  stopped: {stopped}  still to screen: {len(to_full)}")
    print(f"  title pre-screen: {len(no_title)} titles = ~{tb} batches of 150")
    print(f"  abstract screening if all go through: {len(to_full)} = ~{fb} batches of 40")
    if no_title:
        kept = sum(1 for r in live if (r.get("title_screen") or "").lower() in ("keep", "maybe"))
        seen = sum(1 for r in live if (r.get("title_screen") or "").strip())
        if seen >= 50:
            est = int(len(no_title) * kept / seen)
            print(f"  at the title keep-rate so far ({100 * kept / seen:.0f}%), about {est} would go on "
                  f"to abstract screening = ~{-(-est // 40)} batches")
    print("  rough guide: one session handles ~10-20 abstract batches or ~20-40 title batches")


def by_source(a) -> None:
    """Relevance per source file (= per query) - precision estimates and low-yield queries."""
    rows, _ = read(Path(a.corpus))
    col, _, _ = STAGES[a.stage]
    hi, mid = HIGH[a.stage], MID[a.stage]
    agg: dict[str, dict] = {}
    for r in rows:
        v = (r.get(col) or "").strip()
        if not v or v == "stopped":
            continue
        srcs = [s for s in (r.get("source_files") or "").split("; ") if s] or ["(unknown)"]
        for s in srcs:
            d = agg.setdefault(s, {"n": 0, "hi": 0, "mid": 0, "unique_hi": 0})
            d["n"] += 1
            d["hi"] += v in hi
            d["mid"] += v in mid
            d["unique_hi"] += (v in hi and len(srcs) == 1)
    print(f"{'source (query)':28s} {'screened':>8s} {'high':>5s} {'mid':>5s} {'precision':>9s} {'unique high':>11s}")
    for s, d in sorted(agg.items()):
        prec = (d["hi"] + (d["mid"] if a.count_mid else 0)) / d["n"]
        print(f"{s[:28]:28s} {d['n']:8d} {d['hi']:5d} {d['mid']:5d} {100 * prec:8.0f}% {d['unique_hi']:11d}")
    print("\nprecision = high" + (" + mid" if a.count_mid else "") + " / screened. "
          "'unique high' = high-relevance records found ONLY by that query.")


def stop(a) -> None:
    path = Path(a.corpus)
    rows, cols = read(path)
    col, rcol, _ = STAGES[a.stage]
    for c in (col, rcol, f"{col}_at", f"{col}_batch", f"{col}_by"):
        if c not in cols:
            cols.append(c)
    now = datetime.now().isoformat(timespec="seconds")
    n = 0
    for r in rows:
        cand = full_candidate(r, False) if a.stage == "full" else \
            (not (r.get(col) or "").strip() and eligible(r, False)
             and not (a.stage == "title" and (r.get("score") or "").strip()))
        if cand:
            r[col], r[rcol], r[f"{col}_at"], r[f"{col}_batch"], r[f"{col}_by"] = \
                "stopped", a.reason, now, "stop", "rule"
            n += 1
    write(path, rows, cols)
    print(f"Marked {n} unscreened records as 'stopped' ({a.reason}). They stay in the corpus.")


def mark(a) -> None:
    """Set record_format for some records, in the corpus and in copies such as the shortlist."""
    ids = {x for v in a.ids for x in v.replace(",", " ").split()}   # "a b" or "a,b": zsh does not split $ids
    unknown = ids - {r["id"] for r in read(Path(a.corpus))[0]}
    if unknown:
        sys.exit(f"Unknown id(s) in {a.corpus}: {', '.join(sorted(unknown))} - nothing changed.")
    for f in [a.corpus] + a.also:
        rows, cols = read(Path(f))
        if "record_format" not in cols:
            cols.append("record_format")
        hit = {r["id"] for r in rows if r["id"] in ids}
        for r in rows:
            if r["id"] in hit:
                r["record_format"] = a.format
        write(Path(f), rows, cols)
        print(f"{f}: {len(hit)} record(s) marked {a.format}")


def top(a) -> None:
    rows, cols = read(Path(a.corpus))
    sel = [r for r in rows if num(r.get(a.score_col)) >= a.min_score and eligible(r, False)]
    keep = only_ids(a.only)
    if keep is not None:
        sel = [r for r in sel if r["id"] in keep]
    if a.topic:
        sel = [r for r in sel if (r.get("topic") or "") in a.topic]
    sort_col = a.sort_by if a.sort_by in cols else None
    sel.sort(key=lambda r: (-num(r.get(a.score_col)), -num(r.get("score")),
                            -num(r.get(sort_col)) if sort_col else 0,
                            -num(r.get("kw_score")), r.get("year", "")))
    n_all = len(sel)
    if a.max_n and n_all > a.max_n:
        sel = sel[:a.max_n]
        print(f"{n_all} records qualify; capped at --max-n {a.max_n} "
              f"(ordered by {a.score_col}{', ' + sort_col if sort_col else ''}, kw_score).")
    if not sel:
        sys.exit(f"No records with {a.score_col} >= {a.min_score} - nothing written (check --score-col / --only).")
    write(Path(a.out), sel, cols)
    print(f"{len(sel)} records with {a.score_col} >= {a.min_score} -> {a.out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, stage=True):
        p.add_argument("corpus")
        if stage:
            p.add_argument("--stage", choices=STAGES, default="full")
        return p

    e = common(sub.add_parser("export"))
    e.add_argument("--batch-size", type=int, default=40)
    e.add_argument("--max-abstract", type=int, default=1800)
    e.add_argument("--only-title-keep", action="store_true")
    e.add_argument("--priority-scores", nargs="*", default=["3"],
                   help="priority stage: which first-pass scores to include")
    e.add_argument("--include-excluded", action="store_true")
    e.add_argument("--order", choices=["kw", "file", "random"], default="kw")
    e.add_argument("--seed", type=int, default=1)
    e.add_argument("--limit", type=int, default=0, help="export at most N records")
    e.add_argument("--out", default="lit-review/rank_batches")
    e.add_argument("--prefix", default="", help="batch file prefix (default: the stage); e.g. 'check'")
    e.add_argument("--only", help="only records whose id is in this CSV (e.g. the shortlist)")
    e.add_argument("--text-dir", default="lit-review/text", help="fulltext stage: extracted text files")
    p = common(sub.add_parser("apply"))
    p.add_argument("scores", nargs="+")
    p.add_argument("--by", default="claude", help="who screened: claude / subagent / user")
    y = common(sub.add_parser("yield"))
    y.add_argument("--last", type=int, default=3)
    y.add_argument("--min-records", type=int, default=100)
    common(sub.add_parser("stats"), stage=False)
    q = common(sub.add_parser("qc-export"))
    q.add_argument("--n", type=int, default=40)
    q.add_argument("--seed", type=int, default=7)
    q.add_argument("--max-abstract", type=int, default=1800)
    q.add_argument("--out", default="lit-review/rank_batches")
    q.add_argument("--text-dir", default="lit-review/text", help="fulltext stage: extracted text files")
    c = common(sub.add_parser("qc-compare"))
    c.add_argument("scores")
    common(sub.add_parser("effort"), stage=False)
    b = common(sub.add_parser("by-source"))
    b.add_argument("--count-mid", action="store_true", help="count maybe/score-2 as relevant")
    s = common(sub.add_parser("stop"))
    s.add_argument("--reason", required=True)
    t = common(sub.add_parser("top"), stage=False)
    t.add_argument("--min-score", type=float, default=3)
    t.add_argument("--topic", nargs="*")
    t.add_argument("--max-n", type=int, default=0, help="cap shortlist size")
    t.add_argument("--sort-by", default="priority", help="secondary sort column if present")
    t.add_argument("--out", default="lit-review/shortlist.csv")
    t.add_argument("--score-col", default="score", help="score column to select on (e.g. fulltext_score)")
    t.add_argument("--only", help="only records whose id is in this CSV")
    m = common(sub.add_parser("mark"), stage=False)
    m.add_argument("--ids", nargs="+", required=True, help="record ids (space- or comma-separated)")
    m.add_argument("--format", choices=sorted(FORMATS), required=True)
    m.add_argument("--also", nargs="*", default=[], help="other CSVs with the same records (e.g. shortlist.csv)")
    a = ap.parse_args()
    {"mark": mark, "export": export, "apply": apply, "yield": yield_, "stats": stats, "qc-export": qc_export,
     "qc-compare": qc_compare, "by-source": by_source, "effort": effort, "stop": stop, "top": top}[a.cmd](a)


if __name__ == "__main__":
    main()
