"""CSV helpers shared by the offline scripts: tolerate Excel re-saves (BOM, ';' separator)."""

from __future__ import annotations

import csv
from pathlib import Path


def read_rows(path) -> tuple[list[dict], list[str]]:
    path = Path(path)
    with open(path, newline="", encoding="utf-8-sig") as fh:
        head = fh.readline()
        fh.seek(0)
        delim = ";" if head.count(";") > head.count(",") else ","
        rd = csv.DictReader(fh, delimiter=delim)
        rows = [{k: (v if v is not None else "") for k, v in r.items() if k is not None} for r in rd]
        return rows, list(rd.fieldnames or [])


def write_rows(path, rows: list[dict], cols: list[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
