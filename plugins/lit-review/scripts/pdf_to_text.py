#!/usr/bin/env python3
"""Extract text from PDFs so Claude can read and summarise them.

Writes <text_dir>/<id>.txt for every PDF that has no text file yet. PDFs are found through
pdf_status.csv (fetch_pdfs.py), so papers kept in your reference library are read where
they are - nothing is copied into the project. Uses `pdftotext` (poppler) when installed,
otherwise pdfplumber. Reports PDFs that yield little text (probably scans - these need
OCR or reading as images).

Usage (from the project root):
    python3 lit-review/scripts/pdf_to_text.py --status lit-review/pdfs/pdf_status.csv --out lit-review/text --strip-references
    python3 lit-review/scripts/pdf_to_text.py --status ... --root linked=/path/where/the/library/folder/is/mounted
    python3 lit-review/scripts/pdf_to_text.py lit-review/pdfs --out lit-review/text      (a folder of <id>.pdf)

Exits with an error listing the PDFs it could not reach (e.g. the library folder is not
connected to this session), after extracting all the others.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows  # noqa: E402
import _library as LIB  # noqa: E402


def extract(p: Path) -> str:
    why = "pdftotext not installed"
    try:
        r = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, timeout=120)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "replace")
        why = f"pdftotext failed: {r.stderr.decode('utf-8', 'replace').strip()[:120]}"
    except FileNotFoundError:
        pass
    except subprocess.TimeoutExpired:
        why = "pdftotext timed out"
    try:
        import pdfplumber  # type: ignore
    except ImportError:
        raise RuntimeError(f"{why}; pdfplumber (the fallback) is not installed")
    with pdfplumber.open(p) as pdf:
        return "\n\n".join((pg.extract_text() or "") for pg in pdf.pages)


def strip_refs(t: str) -> str:
    m = list(re.finditer(r"\n\s*(references|bibliography|literature cited)\s*\n", t, re.I))
    if m and m[-1].start() > len(t) * 0.5:
        return t[:m[-1].start()] + "\n\n[references removed]\n"
    return t


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf_dir", nargs="?", help="folder of <id>.pdf files (instead of --status)")
    ap.add_argument("--status", help="pdf_status.csv from fetch_pdfs.py")
    ap.add_argument("--root", action="append", default=[], metavar="NAME=PATH",
                    help="where a library folder is mounted here (e.g. linked=/mnt/Papers)")
    ap.add_argument("--out", default="lit-review/text")
    ap.add_argument("--strip-references", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if bool(a.pdf_dir) == bool(a.status):
        sys.exit("Give either --status lit-review/pdfs/pdf_status.csv or a PDF folder.")

    jobs: list[tuple[str, Path | None, str]] = []   # (id, path, problem)
    if a.status:
        rts = LIB.roots(LIB.load(), LIB.parse_roots(a.root))
        st = Path(a.status)
        for row in read_rows(st)[0]:
            if row.get("status") != "found":
                continue
            try:
                jobs.append((row["id"], LIB.status_path(row, rts, st.parent), ""))
            except KeyError as e:
                jobs.append((row["id"], None, str(e)))
    else:
        jobs = [(p.stem, p, "") for p in sorted(Path(a.pdf_dir).iterdir())
                if p.is_file() and p.suffix.lower() == ".pdf"]

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    done = low = 0
    unreachable, failed = [], []
    for rid, p, problem in jobs:
        dest = out / f"{rid}.txt"
        if dest.exists() and not a.force:
            continue
        if p is None or not p.is_file():
            unreachable.append(f"{rid}: {problem or p}")
            continue
        try:
            t = extract(p)
        except Exception as e:  # noqa: BLE001 - reported below; the other PDFs are still extracted
            failed.append(f"{rid}: {p.name} ({type(e).__name__}: {e})")
            continue
        t = re.sub(r"[ \t]+\n", "\n", t)
        t = re.sub(r"\n{3,}", "\n\n", t)
        if a.strip_references:
            t = strip_refs(t)
        dest.write_text(t, encoding="utf-8")
        words = len(t.split())
        done += 1
        if words < 500:
            low += 1
            print(f"  {rid}: only {words} words - probably scanned; read the PDF pages as images ({p})")
    print(f"Extracted {done} file(s) to {out}" + (f"; {low} look like scans" if low else ""))
    if unreachable or failed:
        for x in unreachable:
            print(f"  NOT REACHABLE {x}", file=sys.stderr)
        for x in failed:
            print(f"  FAILED {x}", file=sys.stderr)
        sys.exit(f"{len(unreachable)} PDF(s) not reachable, {len(failed)} failed. Connect the library "
                 "folder to this session (or pass --root NAME=<folder>) and re-run.")


if __name__ == "__main__":
    main()
