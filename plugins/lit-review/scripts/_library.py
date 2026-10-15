"""Per-project reference-library settings (lit-review/library.json) and PDF locations.

library.json is written during project setup (setup-library skill, library_setup.py). It
says where the user's PDFs live, so the PDF steps can find papers already in the library,
save new ones where the user keeps them, and never duplicate them inside the project.
Every location on the user's computer comes from this file (or from the user) - nothing
is hard-coded; only paths inside the project (lit-review/...) are fixed conventions.

PDF locations are recorded as (root, relative path), so the same pdf_status.csv works when a
folder is mounted somewhere else (e.g. in a Cowork session). Roots: project, linked,
storage, folder1..N (pdf_folders), abs (absolute path). Override a root with
--root NAME=PATH or LIT_REVIEW_ROOTS="linked=/path;storage=/path".
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

LIT_DIR = Path(__file__).resolve().parent.parent      # lit-review/
PROJECT_ROOT = LIT_DIR.parent
CONFIG = LIT_DIR / "library.json"

# name: (kind, description)
FIELDS = {
    "manager": ("choice", "zotero | endnote | mendeley | other | none"),
    "zotero_access": ("choice", "web-api | local-api | none - how scripts look items up in Zotero"),
    "files": ("choice", "linked | stored - how the library keeps its PDFs"),
    "linked_dir": ("path", "base folder for linked files (Zotero: Linked Attachment Base Directory)"),
    "storage_dir": ("path", "Zotero storage folder for stored files (<Zotero data directory>/storage)"),
    "save_subfolder": ("str", "subfolder of linked_dir for new PDFs (empty = linked_dir itself)"),
    "naming": ("str", "file-name template for new PDFs (Zotero 7 template or Zotero 6 format string)"),
    "collection": ("str", "Zotero collection to put new items in"),
    "pdf_folders": ("list", "other folders with PDFs to search (EndNote, Mendeley, plain folders)"),
    "save_into_library": ("bool", "save newly found PDFs into linked_dir instead of lit-review/pdfs"),
    "proxy_prefix": ("str", "library proxy prefix for links, e.g. https://<proxy host>/login?url="),
    "browser": ("str", "browser that open_papers.py uses (macOS app name, e.g. Google Chrome)"),
}
CHOICES = {
    "manager": {"zotero", "endnote", "mendeley", "other", "none"},
    "zotero_access": {"web-api", "local-api", "none"},
    "files": {"linked", "stored"},
}
DEFAULTS = {
    "manager": "none", "zotero_access": "none", "files": "stored", "linked_dir": "",
    "storage_dir": "", "save_subfolder": "", "naming": "", "collection": "", "pdf_folders": [],
    "save_into_library": False, "proxy_prefix": "", "browser": "",
}
ZOTERO_DEFAULT_TEMPLATE = '{{ firstCreator suffix=" - " }}{{ year suffix=" - " }}{{ title truncate="100" }}'


def validate(cfg: dict) -> None:
    unknown = set(cfg) - set(FIELDS)
    if unknown:
        raise ValueError(f"unknown library.json field(s): {', '.join(sorted(unknown))}")
    for k, allowed in CHOICES.items():
        if cfg.get(k, DEFAULTS[k]) not in allowed:
            raise ValueError(f"{k} must be one of {' | '.join(sorted(allowed))} (got {cfg.get(k)!r})")
    if not isinstance(cfg.get("pdf_folders", []), list):
        raise ValueError("pdf_folders must be a list of folder paths")
    if not isinstance(cfg.get("save_into_library", False), bool):
        raise ValueError("save_into_library must be true or false")
    if cfg.get("save_into_library"):
        if cfg.get("files") != "linked" or not cfg.get("linked_dir"):
            raise ValueError("save_into_library needs files = linked and a linked_dir")
        if not cfg.get("naming"):
            raise ValueError("save_into_library needs a naming template (the library's file-name scheme)")
        render_name(cfg["naming"], {"title": "Test title", "authors": "Smith, A", "year": "2020"})
    if cfg.get("manager") != "zotero" and cfg.get("zotero_access", "none") != "none":
        raise ValueError("zotero_access is only used when manager = zotero")


def load() -> dict:
    """Settings with defaults filled in; '_configured' says whether library.json exists."""
    cfg = dict(DEFAULTS)
    if CONFIG.exists():
        raw = json.loads(CONFIG.read_text(encoding="utf-8"))
        validate(raw)
        cfg.update(raw)
        cfg["_configured"] = True
    else:
        cfg["_configured"] = False
    return cfg


def save(cfg: dict) -> None:
    clean = {k: v for k, v in cfg.items() if not k.startswith("_")}
    validate(clean)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def uses_library(cfg: dict) -> bool:
    return cfg.get("manager", "none") != "none" or bool(cfg.get("pdf_folders"))


# ------------------------------------------------------------------ locations
def parse_roots(pairs: list[str] | None) -> dict[str, Path]:
    out: dict[str, Path] = {}
    items = [x for x in (os.environ.get("LIT_REVIEW_ROOTS", "").split(";")) if x.strip()] + list(pairs or [])
    for item in items:
        if "=" not in item:
            raise ValueError(f"--root expects NAME=PATH (got {item!r})")
        k, v = item.split("=", 1)
        out[k.strip()] = Path(v.strip()).expanduser()
    return out


def roots(cfg: dict, overrides: dict[str, Path] | None = None) -> dict[str, Path]:
    r: dict[str, Path] = {"project": PROJECT_ROOT}
    if cfg.get("linked_dir"):
        r["linked"] = Path(cfg["linked_dir"]).expanduser()
    if cfg.get("storage_dir"):
        r["storage"] = Path(cfg["storage_dir"]).expanduser()
    for i, f in enumerate(cfg.get("pdf_folders") or [], 1):
        r[f"folder{i}"] = Path(f).expanduser()
    r.update(overrides or {})
    return r


def to_loc(path: Path, rts: dict[str, Path]) -> tuple[str, str]:
    """(root name, relative path) for an existing file; the most specific root wins."""
    p = Path(path).expanduser().resolve()
    best = None
    for name, root in rts.items():
        try:
            rel = p.relative_to(root.resolve())
        except (ValueError, OSError):
            continue
        if best is None or len(rel.parts) < len(best[1].parts):
            best = (name, rel)
    return (best[0], best[1].as_posix()) if best else ("abs", str(p))


def resolve(root: str, rel: str, rts: dict[str, Path]) -> Path:
    if root == "abs":
        return Path(rel)
    if root not in rts:
        raise KeyError(f"location root '{root}' is not set - check library.json or pass --root {root}=<folder>")
    return rts[root] / rel


def status_path(row: dict, rts: dict[str, Path], out_dir: Path) -> Path | None:
    """File path of a pdf_status.csv row (also reads the 0.6 format with only a 'file' column)."""
    if row.get("root") and row.get("path"):
        return resolve(row["root"], row["path"], rts)
    if row.get("file"):
        return out_dir / row["file"]
    return None


# ------------------------------------------------------------------ file naming
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "das", "du", "le", "la",
              "ten", "ter", "zu", "bin", "ibn", "al", "el", "st", "st.", "mac"}
_SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}


def family_given(name: str) -> str:
    """'Family, Given' for one author name.

    'Smith, Anna' stays as it is; 'Treede RD' (MEDLINE: family name, then initials) becomes 'Treede, RD';
    'Annett Schirmer' (OpenAlex, IEEE: given names first) becomes 'Schirmer, Annett', keeping particles
    ('Ludwig van Beethoven' -> 'van Beethoven, Ludwig') and suffixes ('Jr.')."""
    name = " ".join((name or "").split())
    if not name or "," in name:
        return name
    parts = name.split(" ")
    if len(parts) == 1:
        return name
    if re.fullmatch(r"[A-Z]{1,3}", parts[-1].replace(".", "").replace("-", "")):   # 'Treede RD', 'Chen A.C.N.'
        return f"{' '.join(parts[:-1])}, {parts[-1]}"
    suffix = ""
    if parts[-1].lower() in _SUFFIXES and len(parts) > 2:
        suffix, parts = parts[-1], parts[:-1]
    i = len(parts) - 1                                    # start of the family name
    while i > 1 and parts[i - 1].lower() in _PARTICLES:
        i -= 1
    given = " ".join(parts[:i])
    return f"{' '.join(parts[i:])}, {given}" + (f", {suffix}" if suffix else "")


def _last_names(rec: dict) -> list[str]:
    names = []
    for a in (rec.get("authors") or "").split(";"):
        a = family_given(a)
        if a:
            names.append(a.split(",")[0].strip())
    return names


def _first_creator(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{names[0]} et al."


def _case(v: str, how: str) -> str:
    if how == "lower":
        return v.lower()
    if how == "upper":
        return v.upper()
    if how == "title":
        return v.title()
    if how == "sentence":
        return v[:1].upper() + v[1:].lower()
    if how in ("snake", "hyphen"):
        return re.sub(r"\s+", "_" if how == "snake" else "-", v.strip().lower())
    raise ValueError(f"naming: case=\"{how}\" is not supported by this script")


def _value(var: str, rec: dict, params: dict) -> str:
    names = _last_names(rec)
    if var == "firstCreator":
        return _first_creator(names)
    if var in ("authors", "creators"):
        mx = int(params.pop("max", len(names) or 1))
        return params.pop("join", ", ").join(names[:mx])
    if var == "year":
        return (rec.get("year") or "")[:4]
    if var == "title":
        return rec.get("title") or ""
    if var == "shortTitle":
        return (rec.get("title") or "").split(":")[0]
    if var == "publicationTitle":
        return rec.get("journal") or ""
    if var == "DOI":
        return rec.get("doi") or ""
    raise ValueError(f"naming: variable '{var}' is not supported by this script - "
                     "choose a simpler template for new files")


def render_name(template: str, rec: dict) -> str:
    """File name (without .pdf) from a Zotero 7 template or a Zotero 6 format string."""
    if "{{" in template:
        if re.search(r"\{\{\s*(if|elseif|else|endif)\b", template):
            raise ValueError("naming: {{ if }} blocks are not supported by this script")
        tag = re.compile(r'\{\{\s*(\w+)((?:\s+\w+="(?:[^"\\]|\\.)*")*)\s*\}\}')

        def sub(m):
            params = dict(re.findall(r'(\w+)="((?:[^"\\]|\\.)*)"', m.group(2)))
            v = _value(m.group(1), rec, params)
            if "truncate" in params:
                v = v[:int(params.pop("truncate"))].rstrip()
            if "case" in params:
                v = _case(v, params.pop("case"))
            pre, suf = params.pop("prefix", ""), params.pop("suffix", "")
            if params:
                raise ValueError(f"naming: parameter(s) {', '.join(params)} not supported by this script")
            return f"{pre}{v}{suf}" if v else ""
        name = tag.sub(sub, template)
        if "{{" in name:
            raise ValueError(f"naming: could not read template {template!r}")
    else:  # Zotero 6: {%c - }{%y - }{%t{50}}
        def sub6(m):
            pre, code, n, suf = m.group(1), m.group(2), m.group(3), m.group(4)
            names = _last_names(rec)
            v = {"c": _first_creator(names), "a": names[0] if names else "",
                 "y": (rec.get("year") or "")[:4], "t": rec.get("title") or ""}.get(code)
            if v is None:
                raise ValueError(f"naming: %{code} is not supported by this script")
            if n:
                v = v[:int(n)].rstrip()
            return f"{pre}{v}{suf}" if v else ""
        name = re.sub(r"\{([^{}%]*)%(\w)(?:\{(\d+)\})?([^{}]*)\}", sub6, template)
    name = " ".join(_BAD.sub("", name).split()).strip(" .")
    if not name:
        raise ValueError("naming: the template produced an empty file name")
    b = name.encode("utf-8")[:200]  # file systems limit names in bytes (255), leave room for " (2).pdf"
    return b.decode("utf-8", "ignore").rstrip(" .")


def unique_path(folder: Path, stem: str) -> Path:
    p = folder / f"{stem}.pdf"
    n = 2
    while p.exists():
        p = folder / f"{stem} ({n}).pdf"
        n += 1
    return p
