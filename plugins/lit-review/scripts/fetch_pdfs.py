#!/usr/bin/env python3
"""Find and download full-text PDFs for records in a shortlist CSV.

Sources, tried in order (change with --sources):
  zotero     your Zotero library, looked up through the Zotero Web API (ZOTERO_API_KEY +
             ZOTERO_USER_ID or ZOTERO_GROUP_ID in the key file) or Zotero's local API
             (zotero_access = local-api in library.json; Zotero must be running with
             "Allow other applications on this computer to communicate with Zotero" on)
  library    PDFs in your library folders (library.json: linked_dir, storage_dir,
             pdf_folders), matched by file name - or, with --deep-scan, by the DOI or title
             on the first pages (slow the first time; cached)
  unpaywall  legal open-access copies by DOI (needs only EMAIL)
  openalex   open-access locations by DOI
  europepmc  open-access PMC copies (biomedical)
  elsevier   ScienceDirect full text via ELSEVIER_API_KEY - only content your institution
             subscribes to, from the campus network/VPN or with ELSEVIER_INSTTOKEN

PDFs already in your library are used where they are - never copied into the project.
New downloads are saved into your linked-files folder with your naming scheme when
library.json says save_into_library = true, otherwise as lit-review/pdfs/<id>.pdf. A new
download for a paper Zotero does not have stays in lit-review/pdfs/ until Zotero has
imported it (Zotero copies imported files itself; one in the linked folder would be doubled).
Every download is checked to be a real PDF (Elsevier: more than one page).

Each online source is asked once per paper (pdf_status.csv column 'asked'); --retry-missing
asks again the ones that said "not here". Zotero and the library folders are re-checked
every run. Records with record_format = abstract-only (conference abstracts) are skipped.

Usage (from the project root):
    python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs
    python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --sources zotero library
    python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --offline
    python3 lit-review/scripts/fetch_pdfs.py lit-review/shortlist.csv --out lit-review/pdfs --mark-imported

--offline uses only the library folders and the inbox: no keys, no internet.
--inbox-only only matches files dropped into <out>/inbox/ (projects without a library).
--inbox DIR  also picks up PDFs you saved in DIR (e.g. ~/Downloads), changed in the last
             --inbox-days (3) days: matched by DOI/title on the first page and moved into the
             library; every other file is left alone.
--push-zotero imports the shortlisted papers Zotero does not have into the collection selected in
             Zotero (local server, no import dialog); asks first (--yes to skip). New PDFs wait in
             <out> and Zotero copies them in; run again after Find Available PDF.

Outputs in <out>/: pdf_status.csv (id, status, source, root, path, in_library, note),
missing_pdfs.md (links to open; papers with a free copy that needs a browser come first),
and - when new PDFs are not in Zotero yet - lit-review/zotero_import.ris (items with links
to their PDFs, for File > Import) and attach_to_zotero.md (PDFs for items that are already
in Zotero but had no PDF).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _csvio import read_rows, write_rows  # noqa: E402
import _library as LIB  # noqa: E402
import _publishers as PUB  # noqa: E402

_keys = None  # loaded only for online retrieval (never in --offline / --inbox-only mode)
S = None

ALL_SOURCES = ["zotero", "library", "unpaywall", "openalex", "europepmc", "elsevier"]
STATUS_COLS = ["id", "status", "source", "root", "path", "in_library", "note", "asked"]
ONLINE = ("unpaywall", "openalex", "europepmc", "elsevier")


def online():
    """Load keys and an HTTP session on first use."""
    global _keys, S
    if S is None:
        import _deps
        _deps.require("requests")
        import requests
        import _keys as k
        _keys = k
        S = requests.Session()
        S.headers.update({"User-Agent": k.user_agent(),
                          "Accept": "application/pdf,text/html;q=0.8,*/*;q=0.5"})
        print(f"Keys: {k.load()}")
    return S


def ntitle(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).casefold()
    return " ".join(re.findall(r"[^\W_]+", t))   # "_" splits words (file names use it for ":")


def ndoi(d: str) -> str:
    m = re.search(r"10\.\d{4,9}/[^\s\"<>]+", (d or "").lower())
    return m.group(0).rstrip(".,;)") if m else ""


def pdf_pages(data: bytes) -> int | None:
    """Page count, or None when it cannot be determined (compressed object streams, no parser)."""
    import io
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    for mod in ("pypdf", "pdfplumber"):
        try:
            if mod == "pypdf":
                from pypdf import PdfReader  # type: ignore
                return len(PdfReader(io.BytesIO(data)).pages)
            import pdfplumber  # type: ignore
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                return len(pdf.pages)
        except ImportError:
            continue
        except Exception:  # noqa: BLE001 - damaged file
            return 0
    counts = [int(c) for c in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)]
    counts += [int(c) for c in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", data)]
    if counts:
        return max(counts)
    n = len(re.findall(rb"/Type\s*/Page[^s]", data))
    return n or None


def is_pdf(data: bytes, min_pages: int = 1) -> bool:
    if not data[:1024].lstrip().startswith(b"%PDF") or b"%%EOF" not in data[-4096:]:
        return False
    pages = pdf_pages(data)
    if pages is None:  # cannot count - accept unless a multi-page check was required
        return min_pages <= 1
    return pages >= min_pages


def get_pdf(url: str, headers: dict | None = None, depth: int = 0) -> bytes | None:
    """Download url; if it is an HTML landing page, follow its citation_pdf_url once."""
    try:
        r = online().get(url, headers=headers, timeout=60, allow_redirects=True)
    except Exception:  # noqa: BLE001 - an unreachable OA link just means "try the next one"
        return None
    if r.status_code != 200:
        return None
    if is_pdf(r.content):
        return r.content
    if depth == 0 and "html" in r.headers.get("content-type", ""):
        m = re.search(r'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)', r.text, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url', r.text, re.I)
        if m:
            return get_pdf(urljoin(r.url, html.unescape(m.group(1))), headers, depth + 1)
    return None


def pdf_text(p: Path, pages: int = 2) -> str:
    try:
        out = subprocess.run(["pdftotext", "-l", str(pages), str(p), "-"], capture_output=True, timeout=60)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.decode("utf-8", "replace")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(p) as pdf:
            return "\n".join((pg.extract_text() or "") for pg in pdf.pages[:pages])
    except Exception:  # noqa: BLE001 - unreadable PDF: no text to match on
        return ""


class Hit:
    """A source result: new bytes to save, or an existing file to reference in place."""

    def __init__(self, info: str, data: bytes | None = None, path: Path | None = None,
                 in_zotero: bool = False, oa_urls: list[str] | None = None, unattached: bool = False):
        self.info, self.data, self.path, self.in_zotero = info, data, path, in_zotero
        self.oa_urls = oa_urls or []  # an open-access copy exists here but the script could not download it
        self.unattached = unattached  # a PDF in Zotero that is not attached to the paper's item


# ------------------------------------------------------------------ first-page text of PDFs (cached)
def text_index(files: list[Path], cache: Path) -> dict:
    """{path: [size, mtime, dois on the first pages, normalised first-page text]}, cached by size + mtime."""
    if not shutil.which("pdftotext"):
        try:
            import pdfplumber  # type: ignore # noqa: F401
        except ImportError:
            sys.exit("Reading PDFs needs pdftotext (brew install poppler) or pdfplumber.")
    old = json.loads(cache.read_text()) if cache.exists() else {}
    unreadable = 0
    out = {}
    for n, p in enumerate(files, 1):
        st = p.stat()
        k = str(p)
        if k in old and old[k][:2] == [st.st_size, int(st.st_mtime)] and old[k][3]:
            out[k] = old[k]
        else:
            t = pdf_text(p)
            if not t.strip():  # not cached, so it is tried again next time
                unreadable += 1
                continue
            dois = [ndoi(x) for x in re.findall(r"10\.\d{4,9}/[^\s\"<>]+", t.lower())[:5]]
            out[k] = [st.st_size, int(st.st_mtime), dois, ntitle(t[:6000])]
        if n % 200 == 0:
            print(f"  first-page index: {n}/{len(files)}")
            cache.write_text(json.dumps(out))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    if unreadable:
        print(f"  {unreadable} PDFs gave no text (scans or damaged) - matched by file name only", file=sys.stderr)
    return out


def match_text(rec: dict, index: dict) -> Path | None:
    doi, t = ndoi(rec.get("doi", "")), ntitle(rec.get("title", ""))
    for k, (_, _, dois, headtext) in index.items():
        if (doi and doi in dois) or (len(t) > 20 and t in headtext):
            return Path(k)
    return None


# ------------------------------------------------------------------ Zotero
class Zotero:
    LOCAL = "http://localhost:23119/api/users/0"
    FMT = 2  # index format: bump when the cached fields change

    def __init__(self, cache: Path, access: str, rts: dict[str, Path]):
        online()
        self.rts = rts
        self.access = access
        if access == "local-api":
            self.base, self.h = self.LOCAL, {"Zotero-API-Version": "3"}
        else:
            key = _keys.get("ZOTERO_API_KEY")
            uid, gid = _keys.get("ZOTERO_USER_ID"), _keys.get("ZOTERO_GROUP_ID")
            self.base = (f"https://api.zotero.org/groups/{gid}" if gid else
                         f"https://api.zotero.org/users/{uid}" if uid and key else "")
            self.h = {"Zotero-API-Key": key, "Zotero-API-Version": "3"} if key else {}
        self.cache = cache
        self.by_doi: dict[str, list[str]] = {}
        self.by_title: dict[str, list[str]] = {}
        self.loose: dict[str, dict] = {}      # PDF attachments without a parent item
        self.new_loose: set[str] = set()      # ... that were not there at the last run
        self.dups: dict[str, list[str]] = {}  # record id -> Zotero item keys, when several items match
        self._loose_text = None
        self.ok = bool(self.base)
        if self.ok:
            self._index()
        else:
            print("Zotero: skipped - no ZOTERO_API_KEY + ZOTERO_USER_ID/ZOTERO_GROUP_ID in the key file "
                  "and zotero_access is not local-api.")

    def _index(self):
        had_cache = self.cache.exists()
        idx = json.loads(self.cache.read_text()) if had_cache else {}
        old_loose = {k for k, v in idx.get("items", {}).items() if v.get("loose")}
        # the local API has no /deleted endpoint, so its index is rebuilt every run (it is fast);
        # a different library, access route or index format also means a rebuild
        if self.access == "local-api" or idx.get("base") != self.base or idx.get("fmt") != self.FMT:
            idx = {}
        ver = idx.get("version", 0)
        items = idx.get("items", {})
        start = 0
        try:
            while True:
                r = S.get(f"{self.base}/items/top", headers={**self.h, "If-Modified-Since-Version": str(ver)},
                          params={"format": "json", "limit": 100, "start": start, "since": ver}, timeout=60)
                if r.status_code == 304:
                    break
                r.raise_for_status()
                batch = r.json()
                for it in batch:
                    d = it.get("data", {})
                    if d.get("itemType") == "attachment":
                        if d.get("contentType") == "application/pdf":
                            items[it["key"]] = {"loose": d.get("linkMode", ""), "path": d.get("path", ""),
                                                "filename": d.get("filename", ""), "title": d.get("title", "")}
                        else:
                            items.pop(it["key"], None)
                        continue
                    if d.get("itemType") == "note":
                        continue
                    extra_doi = ndoi(d.get("extra", "")) if "doi" in d.get("extra", "").lower() else ""
                    items[it["key"]] = {"doi": ndoi(d.get("DOI", "")) or extra_doi or ndoi(d.get("url", "")),
                                        "title": ntitle(d.get("title", ""))}
                new_ver = int(r.headers.get("Last-Modified-Version", ver))
                if len(batch) < 100:
                    ver = new_ver
                    break
                start += 100
            if idx.get("version"):  # web API: items deleted since the last run (the incremental update misses them)
                dr = S.get(f"{self.base}/deleted", headers=self.h, params={"since": idx["version"]}, timeout=60)
                if dr.status_code == 200:
                    for k in dr.json().get("items", []):
                        items.pop(k, None)
                else:
                    print(f"Zotero: could not check for deleted items (HTTP {dr.status_code}); "
                          "papers deleted from Zotero may still count as present.", file=sys.stderr)
        except Exception as e:  # noqa: BLE001 - re-raised as a clear stop: an unchecked library would duplicate items
            where = " Is Zotero running, with the local API enabled?" if self.access == "local-api" else \
                " Check the Zotero key and user/group ID (check_keys.py --ping)."
            sys.exit(f"Zotero could not be read ({_keys.redact(e)}).{where} Fix it, or run without Zotero: "
                     "--sources library unpaywall openalex europepmc elsevier")
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        self.cache.write_text(json.dumps({"base": self.base, "fmt": self.FMT, "version": ver, "items": items}))
        for k, v in items.items():
            if v.get("loose"):
                self.loose[k] = v
                continue
            if v["doi"]:
                self.by_doi.setdefault(v["doi"], []).append(k)
            if v["title"]:
                self.by_title.setdefault(v["title"], []).append(k)
        self.new_loose = set(self.loose) - old_loose if had_cache else set()
        n_items = len(items) - len(self.loose)
        print(f"Zotero ({self.access}): {n_items} library items indexed")
        if self.loose:
            print(f"Zotero: {len(self.loose)} PDF(s) not attached to any item"
                  + (f" ({len(self.new_loose)} new since the last run)" if self.new_loose else "")
                  + " - matched to papers by DOI/title on their first page")

    def find_all(self, rec: dict) -> list[str]:
        """Every Zotero item for this paper (by DOI, then exact title) - duplicates included."""
        if not self.ok:
            return []
        keys = self.by_doi.get(ndoi(rec.get("doi", "")), []) + self.by_title.get(ntitle(rec.get("title", "")), [])
        return list(dict.fromkeys(keys))

    def find(self, rec: dict) -> str | None:
        keys = self.find_all(rec)
        return keys[0] if keys else None

    def _linked_path(self, raw: str) -> Path | None:
        if raw.startswith("attachments:"):  # relative to the Linked Attachment Base Directory
            if "linked" not in self.rts:
                return None
            return self.rts["linked"] / raw[len("attachments:"):]
        return Path(raw).expanduser()

    def _file(self, key: str, d: dict) -> Path | None:
        """Local file of a PDF attachment, if reachable from here."""
        mode = d.get("linkMode") or d.get("loose")
        if mode == "linked_file" and d.get("path"):
            p = self._linked_path(d["path"])
            return p if p and p.is_file() else None
        if mode in ("imported_file", "imported_url") and "storage" in self.rts and d.get("filename"):
            p = self.rts["storage"] / key / d["filename"]
            return p if p.is_file() else None
        return None

    def find_loose(self, rec: dict) -> tuple[str, Path] | None:
        """A PDF attachment without a parent item whose first page matches the paper."""
        if not self.loose:
            return None
        if self._loose_text is None:
            self._loose_files = {}
            for k, v in self.loose.items():
                p = self._file(k, v)
                if p:
                    self._loose_files[str(p)] = k
            self._loose_text = text_index([Path(x) for x in self._loose_files], self.cache.with_name(
                ".zotero_unattached_text.json"))
        p = match_text(rec, self._loose_text)
        return (self._loose_files[str(p)], p) if p else None

    def fetch(self, rec: dict) -> Hit | None:
        keys = self.find_all(rec)
        if len(keys) > 1:
            self.dups[rec["id"]] = keys
        notes = []
        for key in keys:  # duplicates: the PDF may hang under any of them
            r = S.get(f"{self.base}/items/{key}/children", headers=self.h, params={"format": "json"}, timeout=60)
            if r.status_code == 404:  # deleted from Zotero since the index was built
                continue
            if r.status_code != 200:
                notes.append(f"item {key}: attachments not readable (HTTP {r.status_code})")
                continue
            for att in r.json():
                d = att.get("data", {})
                if d.get("itemType") != "attachment" or d.get("contentType") != "application/pdf":
                    continue
                p = self._file(att["key"], d)
                if p:
                    kind = "linked" if d.get("linkMode") == "linked_file" else "stored"
                    return Hit(f"zotero-{kind}:{att['key']}", path=p, in_zotero=True)
                if d.get("linkMode") == "linked_file" and d.get("path"):
                    notes.append(f"linked file not reachable here ({d['path']}"
                                 + ("; set linked_dir in library.json" if "linked" not in self.rts else "") + ")")
                elif d.get("linkMode") in ("imported_file", "imported_url"):
                    if self.access == "web-api":
                        # the file endpoint redirects to cloud storage - do not forward the key there
                        fr = S.get(f"{self.base}/items/{att['key']}/file", headers=self.h, timeout=120,
                                   allow_redirects=False)
                        if fr.status_code in (301, 302, 303, 307, 308) and fr.headers.get("Location"):
                            fr = S.get(fr.headers["Location"], timeout=120)
                        if fr.status_code == 200 and is_pdf(fr.content):
                            return Hit(f"zotero-web:{att['key']}", data=fr.content, in_zotero=True)
                    notes.append("stored file not synced to zotero.org and storage_dir not set")
        loose = self.find_loose(rec)
        if loose:
            return Hit(f"zotero-unattached:{loose[0]}", path=loose[1], unattached=True, in_zotero=bool(keys))
        if not keys:
            return None
        dup = f"; {len(keys)} Zotero items for this paper: {', '.join(keys)}" if len(keys) > 1 else ""
        return Hit(f"zotero: item {keys[0]} found but no retrievable PDF"
                   + (f" ({'; '.join(dict.fromkeys(notes))})" if notes else "") + dup, in_zotero=True)


# ------------------------------------------------------------------ library folders
class Folders:
    """PDFs in the user's library folders, matched by file name (and optionally first pages)."""

    def __init__(self, rts: dict[str, Path], cache: Path, deep: bool):
        self.files: list[tuple[Path, str]] = []
        for name, root in rts.items():
            if name == "project":
                continue
            if not root.is_dir():
                print(f"Library folder '{name}' not found here: {root} (pass --root {name}=<folder> "
                      f"if it is mounted elsewhere)", file=sys.stderr)
                continue
            self.files += [(p, ntitle(p.stem)) for p in root.rglob("*")
                           if p.suffix.lower() == ".pdf" and p.is_file()]
        print(f"Library folders: {len(self.files)} PDFs")
        self.deep, self.cache, self.text = deep, cache, None

    def find(self, rec: dict) -> Path | None:
        t = ntitle(rec.get("title", ""))
        if len(t) >= 20:
            names = LIB._last_names(rec)
            year = (rec.get("year") or "")[:4]
            for p, fn in self.files:
                if title_in_name(t, fn) and ((year and year in fn) or (names and ntitle(names[0]) in fn)):
                    return p
        if not self.deep:
            return None
        if self.text is None:
            self.text = text_index([p for p, _ in self.files], self.cache)
        return match_text(rec, self.text)


def title_in_name(t: str, fn: str) -> bool:
    """Does the normalised file name fn contain the title t, allowing for a title cut short in the name
    ('... - Neural coding and perceptual d.pdf')? Needs 40 matching characters, or the whole rest of the
    file name (at least 20 characters) matching the start of the title."""
    i = fn.find(t[:12])
    while i >= 0:
        seg = fn[i:]
        c = 0
        for x, y in zip(seg, t):
            if x != y:
                break
            c += 1
        if c >= 40 or c == len(t) or (c >= 20 and c == len(seg)):
            return True
        i = fn.find(t[:12], i + 1)
    return False


# ------------------------------------------------------------------ open sources
def _api(url, **kw):
    """GET an API; rate limits and server errors raise, so the record is retried next run."""
    r = S.get(url, **kw)
    if r.status_code == 429 or r.status_code >= 500:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r


def unpaywall(rec):
    doi = ndoi(rec.get("doi", ""))
    if not doi:
        return None
    if not _keys.email():
        return Hit("unpaywall: skipped (EMAIL not set in key file)")
    r = _api(f"https://api.unpaywall.org/v2/{quote(doi)}", params={"email": _keys.email()}, timeout=30)
    if r.status_code != 200:
        return None
    j = r.json()
    locs = ([j["best_oa_location"]] if j.get("best_oa_location") else []) + (j.get("oa_locations") or [])
    blocked = []
    for loc in locs:
        for u in (loc.get("url_for_pdf"), loc.get("url")):
            if u:
                data = get_pdf(u)
                if data:
                    return Hit(f"unpaywall:{u}", data=data)
        if loc.get("url") or loc.get("url_for_pdf"):  # the landing page is what a person opens
            blocked.append(loc.get("url") or loc.get("url_for_pdf"))
    return Hit("unpaywall: no OA copy" if not locs else "unpaywall: OA links did not return a PDF",
               oa_urls=list(dict.fromkeys(blocked)))


def openalex(rec):
    doi = ndoi(rec.get("doi", ""))
    if not doi:
        return None
    p = {"mailto": _keys.email()} if _keys.email() else {}
    if _keys.get("OPENALEX_API_KEY"):
        p["api_key"] = _keys.get("OPENALEX_API_KEY")
    r = _api(f"https://api.openalex.org/works/doi:{doi}", params=p, timeout=30)
    if r.status_code != 200:
        return None
    j = r.json()
    urls = [loc.get("pdf_url") for loc in ([j.get("best_oa_location") or {}] + (j.get("locations") or []))]
    urls = list(dict.fromkeys(u for u in urls if u))
    for u in urls:
        data = get_pdf(u)
        if data:
            return Hit(f"openalex:{u}", data=data)
    return Hit("openalex: OA links did not return a PDF", oa_urls=urls) if urls else None


def europepmc(rec):
    q = f'DOI:"{ndoi(rec["doi"])}"' if ndoi(rec.get("doi", "")) else (
        f'EXT_ID:{rec["pmid"]} AND SRC:MED' if rec.get("pmid") else "")
    if not q:
        return None
    r = _api("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
              params={"query": q, "format": "json", "resultType": "lite"}, timeout=30)
    if r.status_code != 200:
        return None
    blocked = []
    for hit in r.json().get("resultList", {}).get("result", []):
        pmcid = hit.get("pmcid")
        if pmcid and hit.get("isOpenAccess") == "Y":
            data = get_pdf(f"https://europepmc.org/articles/{pmcid}?pdf=render")
            if data:
                return Hit(f"europepmc:{pmcid}", data=data)
            blocked.append(f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/")
    return Hit("europepmc: PMC copy exists but did not download", oa_urls=blocked) if blocked else None


def elsevier(rec):
    doi = ndoi(rec.get("doi", ""))
    key = _keys.get("ELSEVIER_API_KEY")
    if not (doi.startswith("10.1016/") and key):
        return None
    h = {"X-ELS-APIKey": key, "Accept": "application/pdf"}
    if _keys.get("ELSEVIER_INSTTOKEN"):
        h["X-ELS-Insttoken"] = _keys.get("ELSEVIER_INSTTOKEN")
    r = _api(f"https://api.elsevier.com/content/article/doi/{doi}", headers=h, timeout=90, allow_redirects=False)
    if r.status_code == 200 and is_pdf(r.content, min_pages=2):
        return Hit("elsevier-api", data=r.content)
    if r.status_code == 200 and is_pdf(r.content):
        return Hit("elsevier: only first-page preview (PDF not entitled - try campus network/VPN; the API's "
                   "text-only full text, without figures, is not used)")
    return Hit(f"elsevier: HTTP {r.status_code}")


# ------------------------------------------------------------------ manual inbox
def match_inbox(inbox: Path, recs: list[dict], have: set[str], days: float = 0) -> list[tuple[str, Path]]:
    """(record id, file) for PDFs dropped into the inbox; extra copies go to inbox/already_have/.

    days > 0 is for a folder that is not ours (Downloads): only PDFs changed within that many days are
    read, only DOI/title matches count (not the file name), and files are never moved aside or reported
    when they match nothing."""
    matched: list[tuple[str, Path]] = []
    if not inbox.is_dir():
        return matched
    external = days > 0
    cutoff = time.time() - days * 86400
    by_doi = {ndoi(r.get("doi", "")): r["id"] for r in recs if ndoi(r.get("doi", ""))}
    titles = [(ntitle(r.get("title", "")), r["id"]) for r in recs if len(ntitle(r.get("title", ""))) > 20]
    ids = {r["id"] for r in recs}
    for p in sorted(x for x in inbox.iterdir() if x.is_file() and x.suffix.lower() == ".pdf"
                    and (not external or x.stat().st_mtime >= cutoff)):
        rid = p.stem if (p.stem in ids and not external) else None
        text = ""
        if not rid:
            text = pdf_text(p)
            for d in re.findall(r"10\.\d{4,9}/[^\s\"<>]+", text.lower()):
                if ndoi(d) in by_doi:
                    rid = by_doi[ndoi(d)]
                    break
        if not rid and text:
            nt = ntitle(text[:6000])
            rid = next((i for t, i in titles if t in nt), None)
        if not rid:
            if not external:
                print(f"  inbox: {p.name} - could not match to a record (rename it to <id>.pdf)")
        elif external and (rid in have or rid in {m[0] for m in matched}):
            print(f"  {inbox.name}: {p.name} - {rid} already has a PDF; left where it is")
        elif rid in have or rid in {m[0] for m in matched}:
            park = inbox / "already_have"
            park.mkdir(exist_ok=True)
            if not (park / p.name).exists():
                p.rename(park / p.name)
            print(f"  inbox: {p.name} - {rid} already has a PDF; moved to inbox/already_have/")
        else:
            matched.append((rid, p))
    return matched


# ------------------------------------------------------------------ import file for Zotero
def ris_type(t: str) -> str:
    t = (t or "").split(";")[0].strip()   # corpus type may be "JOUR; Editorial"
    if re.fullmatch(r"[A-Z]{2,6}", t):
        return t
    return "CONF" if re.search(r"conference|proceeding|inproceedings", t, re.I) else "JOUR"


def write_ris(path: Path, recs: list[dict], files: dict[str, Path]) -> None:
    out = []
    for r in recs:
        lines = [f"TY  - {ris_type(r.get('type', ''))}", f"TI  - {' '.join((r.get('title') or '').split())}"]
        # Zotero splits RIS names at the comma: 'First Last' would become a single-field name
        lines += [f"AU  - {LIB.family_given(a)}" for a in (r.get("authors") or "").split(";") if a.strip()]
        for tag, col in (("PY", "year"), ("T2", "journal"), ("DO", "doi"), ("UR", "url")):
            if r.get(col):
                lines.append(f"{tag}  - {' '.join(str(r[col]).split())}")
        if r.get("abstract"):
            lines.append(f"AB  - {' '.join(r['abstract'].split())}")
        lines += [f"KW  - {k.strip()}" for k in (r.get("keywords") or "").split(";") if k.strip()]
        if r["id"] in files:
            lines.append(f"L1  - {files[r['id']]}")
        lines.append("ER  - ")
        out.append("\n".join(lines))
    path.write_text("\n\n".join(out) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ push to Zotero (no import dialog)
ZOTERO_LOCAL = "http://localhost:23119"


def zotero_local(path: str, body: bytes, ctype: str, timeout: int = 120) -> tuple[int, bytes]:
    """POST to Zotero's own connector server (urllib: no proxy settings involved)."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(ZOTERO_LOCAL + path, data=body, method="POST",
                                 headers={"Content-Type": ctype, "X-Zotero-Connector-API-Version": "3"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError as e:
        sys.exit(f"Zotero is not reachable on {ZOTERO_LOCAL} ({e}). Start Zotero and try again.")


def push_to_zotero(ris: Path, n_items: int, wanted_collection: str, assume_yes: bool) -> int:
    """Import ris into the collection selected in Zotero, after the user confirms the target."""
    code, body = zotero_local("/connector/getSelectedCollection", b"{}", "application/json")
    if code != 200:
        sys.exit(f"Zotero did not report its selected collection (HTTP {code}); nothing was imported.")
    sel = json.loads(body)
    if not sel.get("editable"):
        sys.exit(f"The selected location in Zotero ({sel.get('name')}) is read-only; select an editable collection.")
    target = sel.get("name")
    print(f"\nPush {n_items} items to Zotero. Selected collection in Zotero: {target!r}"
          + (f"  (library.json collection: {wanted_collection!r})" if wanted_collection else ""))
    if wanted_collection and target != wanted_collection:
        print("  These differ. Select the right collection in Zotero first, or continue to import into the "
              "selected one.")
    if not assume_yes:
        if not sys.stdin.isatty():
            sys.exit("Not interactive: pass --yes to import into the selected collection without asking.")
        if input("Import into that collection now? [y/N] ").strip().lower() != "y":
            sys.exit("Not imported. Select the collection in Zotero and run again.")
    code, body = zotero_local("/connector/import?session=litrev-" + datetime.now().strftime("%H%M%S"),
                              ris.read_bytes(), "application/x-research-info-systems", timeout=600)
    if code != 201:
        sys.exit(f"Zotero refused the import (HTTP {code}): {body[:200]!r}. Nothing is recorded as imported.")
    got = len(json.loads(body))
    if got != n_items:
        print(f"WARNING: sent {n_items} items, Zotero created {got}. Check the collection for duplicates.",
              file=sys.stderr)
    print(f"Imported {got} items into {target!r}.")
    return got


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--out", default="lit-review/pdfs")
    ap.add_argument("--sources", nargs="*", default=ALL_SOURCES, choices=ALL_SOURCES)
    ap.add_argument("--offline", action="store_true", help="only library folders + inbox (no keys, no internet)")
    ap.add_argument("--inbox-only", action="store_true", help="only match files dropped into <out>/inbox")
    ap.add_argument("--deep-scan", action="store_true",
                    help="library: also match by DOI/title on the first pages of every PDF (cached)")
    ap.add_argument("--retry-missing", action="store_true",
                    help="also re-ask open-access / Elsevier sources that already answered 'not here' (e.g. after "
                         "connecting the VPN); sources not asked yet are always asked")
    ap.add_argument("--include-abstracts", action="store_true",
                    help="also look for records marked as conference/meeting abstracts (record_format = abstract-only)")
    ap.add_argument("--inbox", action="append", default=[], metavar="DIR",
                    help="also pick up PDFs you saved in this folder (e.g. ~/Downloads): matched by DOI/title on "
                         "the first page, moved into the library; other files are left alone")
    ap.add_argument("--inbox-days", type=float, default=3,
                    help="with --inbox: only PDFs changed within this many days (default 3)")
    ap.add_argument("--push-zotero", action="store_true",
                    help="import the shortlisted papers Zotero does not have into the collection selected in Zotero "
                         "(local server, no import dialog); new downloads are staged in <out> and Zotero copies "
                         "them in, so nothing is duplicated")
    ap.add_argument("--yes", action="store_true", help="with --push-zotero: do not ask before importing")
    ap.add_argument("--mark-imported", action="store_true",
                    help="record that zotero_import.ris has been imported into Zotero (offline)")
    ap.add_argument("--root", action="append", default=[], metavar="NAME=PATH",
                    help="where a library folder is mounted here (e.g. linked=/mnt/Papers)")
    ap.add_argument("--limit", type=int, default=0, help="process at most N records (0 = all)")
    a = ap.parse_args()
    ver = Path(__file__).with_name("VERSION")
    print(f"fetch_pdfs.py (lit-review scripts {ver.read_text().strip() if ver.exists() else '?'})")

    cfg = LIB.load()
    rts = LIB.roots(cfg, LIB.parse_roots(a.root))
    if a.push_zotero and not (cfg.get("manager") == "zotero" and cfg.get("zotero_access") != "none"):
        sys.exit("--push-zotero needs manager = zotero and zotero_access = local-api or web-api in library.json "
                 "(it must check what Zotero already has, or it would create duplicates).")
    recs, _ = read_rows(a.csv)
    if not recs:
        sys.exit(f"{a.csv} has no records.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not LIB.uses_library(cfg):  # with a library, manual downloads go through the library instead
        (out / "inbox").mkdir(exist_ok=True)
    status_path = out / "pdf_status.csv"
    status: dict[str, dict] = {r["id"]: r for r in read_rows(status_path)[0]} if status_path.exists() else {}
    for row in status.values():  # 0.6 format: 'file' in <out>
        if row.get("file") and not row.get("path"):
            row["root"], row["path"] = LIB.to_loc(out / row["file"], rts)
        row.setdefault("in_library", "")
    by_id = {r["id"]: r for r in recs}

    def save_status() -> None:
        rows = [status[r["id"]] for r in recs if r["id"] in status] + \
               [v for k, v in status.items() if k not in by_id]
        write_rows(status_path, rows, STATUS_COLS)

    if a.mark_imported:
        n = 0
        for row in status.values():
            if row.get("in_library") == "import":
                row["in_library"] = "yes"
                n += 1
        save_status()
        print(f"Marked {n} records as imported into Zotero.")
        return

    save_lib = bool(cfg.get("save_into_library"))
    if save_lib:
        if "linked" not in rts or not rts["linked"].is_dir():
            sys.exit(f"save_into_library is on, but the linked-files folder is not reachable here: "
                     f"{rts.get('linked')}. Connect it, pass --root linked=<folder>, or change library.json.")
        save_dir = rts["linked"] / cfg.get("save_subfolder", "")
        save_dir.mkdir(parents=True, exist_ok=True)
        unnamed = []
        for r in recs:
            try:
                LIB.render_name(cfg["naming"], r)
            except ValueError as e:
                unnamed.append(f"{r['id']}: {e}")
        if unnamed:
            sys.exit("These records cannot be given a file name with your naming scheme - add the missing "
                     "title/authors/year in the CSV first:\n  " + "\n  ".join(unnamed))
    is_zotero = cfg.get("manager") == "zotero"

    def resolved(row: dict) -> Path | None:
        try:
            return LIB.status_path(row, rts, out)
        except KeyError:
            return None

    def has_pdf(rid: str) -> bool:
        row = status.get(rid, {})
        if row.get("status") == "found":
            p = resolved(row)
            return p is None or p.is_file()  # unknown root (not mounted here): trust the record
        return (out / f"{rid}.pdf").is_file()

    def save_new(rec: dict, data: bytes | None = None, src_file: Path | None = None,
                 to_project: bool = False) -> Path:
        dest = LIB.unique_path(save_dir, LIB.render_name(cfg["naming"], rec)) if save_lib and not to_project \
            else out / f"{rec['id']}.pdf"
        if data is not None:
            dest.write_bytes(data)
        else:
            try:
                src_file.rename(dest)
            except OSError:
                shutil.copy2(src_file, dest)
                src_file.unlink()
        return dest

    zot = None

    def zot_state(rec: dict) -> str:
        """Is the item in Zotero? yes / no / unknown (Zotero not checked)."""
        if zot is None or not zot.ok:
            return "unknown"
        return "yes" if zot.find(rec) else "no"

    def stage(rec: dict) -> bool:
        """A new file for a paper Zotero does not have waits in <out>: Zotero copies it into the library when it
        imports the item (pushed or File > Import). A file already in the linked folder would be copied again as
        a second, renamed file (seen with Zotero 7 and 10)."""
        return (a.push_zotero or save_lib) and zot_state(rec) == "no"

    def record(rec: dict, source: str, path: Path, from_zotero: bool, new: bool, note: str = "",
               inlib: str = "") -> None:
        root, rel = LIB.to_loc(path, rts)
        if inlib:
            pass
        elif not is_zotero:
            inlib = "yes" if (root not in ("project", "abs") and not new) else "n/a"
        elif from_zotero:
            inlib = "yes"
        else:  # a file Zotero does not (yet) link to: new download, inbox file, or found in a folder
            inlib = {"yes": "attach", "no": "import", "unknown": "import" if new else "unknown"}[zot_state(rec)]
        status[rec["id"]] = {"id": rec["id"], "status": "found", "source": source, "root": root,
                             "path": rel, "in_library": inlib, "note": note, "asked": ""}

    sources = [] if a.inbox_only else (["library"] if a.offline else list(a.sources))
    if "zotero" in sources and is_zotero and cfg.get("zotero_access") == "none":
        sources.remove("zotero")
    if "elsevier" in sources:
        try:
            import pypdf  # noqa: F401 - needed to tell a full Elsevier PDF from a one-page preview
        except ImportError:
            sys.exit("The Elsevier source needs pypdf: python3 -m pip install -r lit-review/scripts/requirements.txt")
    if any(s != "library" for s in sources):
        online()
    if "zotero" in sources:
        zot = Zotero(out / ".zotero_index.json", cfg.get("zotero_access") if is_zotero else "web-api", rts)
    if a.push_zotero and not (zot is not None and zot.ok):
        sys.exit("--push-zotero needs the Zotero check to work in this run (a readable Zotero key or the local API, "
                 "and 'zotero' among --sources, not --offline): without it the script cannot tell which papers "
                 "Zotero already has and would create duplicates.")

    try:
        inboxes = [(out / "inbox", 0)] + [(Path(d).expanduser(), a.inbox_days) for d in a.inbox]
        for d, _ in inboxes[1:]:
            if not d.is_dir():
                sys.exit(f"--inbox folder not found: {d}")
        for folder, days in inboxes:
            have_now = {r["id"] for r in recs if has_pdf(r["id"])}
            for rid, p in match_inbox(folder, recs, have_now, days):
                dest = save_new(by_id[rid], src_file=p, to_project=stage(by_id[rid]))
                record(by_id[rid], f"manual:{p.name}", dest, False, True)
                print(f"  {folder.name}: {p.name} -> {dest}")
        save_status()

        # items offered for import / attaching earlier: are they in Zotero now?
        orphans: list[tuple[dict, Path, Path]] = []
        if zot is not None and zot.ok:
            for r in recs:
                row = status.get(r["id"], {})
                if row.get("status") == "found" and row.get("in_library") in ("import", "attach", "unknown",
                                                                              "unattached"):
                    hit = zot.fetch(r)
                    if hit and hit.path and not hit.unattached:
                        staged = out / f"{r['id']}.pdf"
                        old_p = resolved(row)
                        if staged.is_file() and old_p and old_p.resolve() == staged.resolve() \
                                and hit.path.resolve() != staged.resolve():
                            staged.unlink()  # Zotero has copied it into the library
                        elif old_p and old_p.is_file() and old_p.resolve() != hit.path.resolve() \
                                and not row.get("source", "").startswith(("zotero", "library-folder")):
                            orphans.append((r, old_p, hit.path))  # our copy, and Zotero made its own
                        record(r, hit.info, hit.path, True, False)
                    elif hit and hit.unattached:
                        record(r, hit.info, hit.path, False, False, inlib="unattached")
                    elif hit:
                        row["in_library"] = "attach"
                    else:
                        row["in_library"] = "import"
            save_status()

        if sources:
            folders = Folders(rts, LIB.LIT_DIR / ".library_index.json", a.deep_scan) if "library" in sources else None
            fns = {"unpaywall": unpaywall, "openalex": openalex, "europepmc": europepmc, "elsevier": elsevier}
            todo = [r for r in recs if not has_pdf(r["id"])]
            if not a.include_abstracts:
                for r in todo:
                    if (r.get("record_format") or "").strip().lower() == "abstract-only":
                        status[r["id"]] = {"id": r["id"], "status": "abstract-only", "source": "", "root": "",
                                           "path": "", "in_library": "n/a", "asked": "",
                                           "note": "conference/meeting abstract - no full paper to find"}
                todo = [r for r in todo if status.get(r["id"], {}).get("status") != "abstract-only"]
            if a.limit:
                todo = todo[:a.limit]
            print(f"Looking for {len(todo)} PDFs via: {', '.join(sources)}")
            for n, r in enumerate(todo, 1):
                prev_row = status.get(r["id"], {})
                prev = prev_row.get("status")
                # online sources that already answered "not here" are asked again only with --retry-missing;
                # sources not asked yet (e.g. after a --sources zotero library run) are always asked, and the
                # library and Zotero are always re-checked (the user may have saved the paper since)
                asked = set(filter(None, (prev_row.get("asked") or "").split(";"))) \
                    if prev in ("missing", "retry") else set()
                use = [s for s in sources if s not in asked or a.retry_missing]
                notes, got, in_zot, transient, oa_blocked = [], None, False, False, []
                for src in use:
                    if src == "zotero":
                        hit = zot.fetch(r) if zot.ok else None
                    elif src == "library":
                        p = folders.find(r)
                        hit = Hit("library-folder", path=p) if p else None
                    else:
                        try:
                            hit = fns[src](r)
                            asked.add(src)
                        except Exception as e:  # noqa: BLE001 - recorded as 'retry'; the next run asks again
                            hit, transient = Hit(f"{src}: {type(e).__name__} (will retry)"), True
                        time.sleep(0.2)
                    if hit is None:
                        continue
                    in_zot = in_zot or hit.in_zotero
                    if hit.unattached:  # already in Zotero, just not attached to its item: no new download
                        record(r, hit.info, hit.path, False, False, inlib="unattached")
                        got = hit.info
                        break
                    if hit.path:
                        record(r, hit.info, hit.path, hit.in_zotero, False)
                        got = hit.info
                        break
                    if hit.data:
                        web = hit.info.startswith("zotero-web")  # already in Zotero: a local copy only
                        record(r, hit.info, save_new(r, data=hit.data, to_project=web or stage(r)), web, not web)
                        got = hit.info
                        break
                    notes.append(hit.info)
                    oa_blocked += [u for u in hit.oa_urls if u not in oa_blocked]
                if not got:
                    old = prev_row.get("note", "") if prev in ("missing", "retry") else ""
                    # keep earlier answers of sources that were not asked again
                    notes += [x for x in old.split(" | ") if x.split(":")[0] in (asked - set(use))]
                    if oa_blocked:  # a free copy exists but needs a browser: listed first in missing_pdfs.md
                        notes.insert(0, f"OA-BLOCKED {oa_blocked[0]}")
                    elif old.startswith("OA-BLOCKED") and not any(s in use for s in ONLINE[:3]):
                        notes.insert(0, old.split(" | ")[0])
                    zs = "yes" if in_zot else zot_state(r)
                    status[r["id"]] = {"id": r["id"], "status": "retry" if transient else "missing",
                                       "source": "", "root": "", "path": "",
                                       "in_library": "n/a" if not is_zotero else
                                       {"yes": "yes (no PDF)", "no": "no", "unknown": "unknown"}[zs],
                                       "note": " | ".join(notes)[:400],
                                       "asked": ";".join(s for s in ONLINE if s in asked)}
                save_status()
                print(f"  [{n}/{len(todo)}] {r['id']} {'OK  ' + got.split(':')[0] if got else status[r['id']]['status']}"
                      f"  {r.get('title', '')[:70]}")

        for r in recs:  # legacy files already in <out> count as found
            if status.get(r["id"], {}).get("status") != "found" and (out / f"{r['id']}.pdf").is_file():
                record(r, "existing", out / f"{r['id']}.pdf", False, False)
    finally:
        save_status()

    # ---- files for the user
    def write_lists() -> list[dict]:
        """missing_pdfs.md from the current status; returns the missing records."""
        missing = [r for r in recs if status.get(r["id"], {}).get("status") not in ("found", "abstract-only")]
        proxy = cfg.get("proxy_prefix", "")
        pii_cache = out / ".crossref_pii.json"
        if S is not None:  # online run: look up ScienceDirect PIIs for the direct PDF links (cached)
            pii = PUB.fill_pii(missing, pii_cache, S, {"mailto": _keys.email()} if _keys.email() else {})
        else:
            pii = PUB.load_pii(pii_cache)
        if LIB.uses_library(cfg):
            how = ("Open each link (library login / VPN if needed) and save the PDF to your Downloads folder, "
                   "or use the Zotero Connector as a last resort. Then run the script with `--inbox ~/Downloads` "
                   "(or tell Claude) - it moves the PDFs into the library.")
        else:
            how = ("Download each one (library login / VPN if needed) and drop it into the `inbox` folder "
                   "next to this file - any file name works; the next run matches it by DOI or title.")
        lines = ["# PDFs still needed", "", f"{len(missing)} of {len(recs)} records have no PDF yet. {how}", ""]

        def oa_url(r: dict) -> str:
            note = status.get(r["id"], {}).get("note", "")
            return note.split(" | ")[0][len("OA-BLOCKED "):] if note.startswith("OA-BLOCKED ") else ""

        def line(r: dict) -> str:
            lk = PUB.links(r, proxy, pii)
            link = lk["doi"] or lk["fallback"]
            extra = f" - direct PDF ({lk['publisher']}): {lk['direct']}" if lk["direct"] else ""
            if lk["hint"]:
                extra += f" - {lk['publisher']}: {lk['hint']}"
            inz = " (already in Zotero, no PDF)" if status.get(r["id"], {}).get("in_library") == "yes (no PDF)" else ""
            return f"- [ ] `{r['id']}` {r.get('title', '')} ({r.get('year', '')}){inz} - {link}{extra}"

        blocked = [r for r in missing if oa_url(r)]
        if blocked:
            lines += [f"## Free copy exists, but it needs a browser ({len(blocked)})", "",
                      "The open-access copy is online, but the site refused the script. Open the link and save the PDF "
                      "(it goes to your Downloads folder); then run the script with `--inbox ~/Downloads`.", ""]
            lines += [f"{line(r)} - free copy: {oa_url(r)}" for r in blocked]
            lines += [""]
        hand = [r for r in missing if not oa_url(r) and PUB.by_hand(r.get("doi", ""))]
        if hand:
            lines += [f"## Download by hand ({len(hand)})", "",
                      "These sites block the Zotero Connector and scripts. Open the link, download the PDF in the "
                      "browser (to Downloads), then run the script with `--inbox ~/Downloads`.", ""]
            lines += [f"{line(r)} - {PUB.by_hand(r.get('doi', ''))}" for r in hand]
            lines += [""]
        rest = [r for r in missing if not oa_url(r) and r not in hand]
        if blocked or hand:
            lines += ["## Other missing papers", ""]
        # grouped by publisher, so one login / one site at a time
        lines += [line(r) for r in sorted(rest, key=lambda r: (PUB.publisher(r) or "~", r.get("title", "")))]
        abstracts = [r for r in recs if status.get(r["id"], {}).get("status") == "abstract-only"]
        if abstracts:
            lines += ["", f"## Not looked for: conference/meeting abstracts ({len(abstracts)})", "",
                      "Marked as abstract-only at screening (no full paper exists). Run with `--include-abstracts` "
                      "to look anyway.", ""]
            lines += [f"- `{r['id']}` {r.get('title', '')} ({r.get('year', '')})"
                      + (f", {r['journal']}" if r.get("journal") else "") for r in abstracts]
        (out / "missing_pdfs.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return missing

    missing = write_lists()

    ris = LIB.LIT_DIR / "zotero_import.ris"
    attach = out / "attach_to_zotero.md"
    user_rts = LIB.roots(cfg)  # paths as they are on the user's computer, not --root mounts

    def user_path(row: dict) -> Path | None:
        try:
            return LIB.status_path(row, user_rts, out)
        except KeyError:
            return None

    unchecked = zot is None or not zot.ok
    if is_zotero:
        to_import = [r for r in recs if status.get(r["id"], {}).get("in_library") == "import"]
        files = {r["id"]: user_path(status[r["id"]]) for r in to_import}
        linked = rts.get("linked")
        # a file already inside the linked folder is not given to Zotero: it would copy it again as a second,
        # renamed file; the item is imported without it and the file is then listed in attach_to_zotero.md
        files = {k: v for k, v in files.items() if v and not (linked and linked.resolve() in v.resolve().parents)}
        # papers Zotero was checked not to have, still without a PDF: imported as metadata-only items, so the
        # user can select them all and run Find Available PDF
        bare = [r for r in missing if status.get(r["id"], {}).get("in_library") == "no"]
        if a.push_zotero:
            pushed_f = out / ".zotero_pushed.json"
            pushed = set(json.loads(pushed_f.read_text())) if pushed_f.exists() else set()
            batch = [r for r in to_import + bare if r["id"] not in pushed]
            if not batch:
                print("\nPush to Zotero: nothing to import (everything is in Zotero or was pushed earlier; "
                      f"delete {pushed_f} to push again).")
            else:
                write_ris(ris, batch, files)
                push_to_zotero(ris, len(batch), cfg.get("collection", ""), a.yes)
                pushed |= {r["id"] for r in batch}
                pushed_f.write_text(json.dumps(sorted(pushed)))
                for r in batch:
                    if status[r["id"]]["status"] != "found":
                        status[r["id"]]["in_library"] = "yes (no PDF)"
                save_status()
                missing = write_lists()
                print("In Zotero: select the new items > right-click > Find Available PDF. Then run this script "
                      "again (it adds those PDFs to the library and removes the staged copies).")
            to_import = []  # the .ris is not for File > Import in this mode
            if ris.exists():
                ris.unlink()
        elif to_import or bare:
            write_ris(ris, to_import + bare, files)
        elif ris.exists():
            ris.unlink()
        to_attach = [r for r in recs if status.get(r["id"], {}).get("in_library") == "attach"]
        loose = [r for r in recs if status.get(r["id"], {}).get("in_library") == "unattached"]
        if to_attach or loose:
            txt = ""
            if to_attach:
                txt += ("# PDFs for items already in Zotero\n\nDrag each file onto its item in Zotero "
                        "(or right-click the item > Add Attachment > Linked File).\n\n" +
                        "\n".join(f"- {r.get('title', '')} ({r.get('year', '')}): "
                                  f"{user_path(status[r['id']])}" for r in to_attach) + "\n\n")
            if loose:
                txt += ("# PDFs in Zotero that are not attached to their item\n\nIn Zotero, drag the attachment onto "
                        "the paper's item; if the paper has no item, right-click the attachment > Create Parent Item."
                        "\n\n" + "\n".join(f"- {r.get('title', '')} ({r.get('year', '')}): attachment "
                                            f"{status[r['id']]['source'].split(':')[-1]} "
                                            f"({user_path(status[r['id']])})" for r in loose) + "\n")
            attach.write_text(txt, encoding="utf-8")
        elif attach.exists():
            attach.unlink()

    found = len(recs) - len(missing)
    by_src: dict[str, int] = {}
    for r in recs:
        s = status.get(r["id"], {})
        if s.get("status") == "found":
            k = s.get("source", "").split(":")[0]
            by_src[k] = by_src.get(k, 0) + 1
    retry = sum(1 for r in recs if status.get(r["id"], {}).get("status") == "retry")
    print(f"\n{found}/{len(recs)} PDFs available ({', '.join(f'{k} {v}' for k, v in sorted(by_src.items()))}).")
    print(f"Missing: {len(missing)} - list with links: {out / 'missing_pdfs.md'}")
    if retry:
        print(f"{retry} record(s) hit a network/server error and are retried on the next run.")
    if is_zotero and ris.exists():
        print(f"New items for Zotero: {ris} (File > Import)")
        if unchecked:
            print("WARNING: Zotero was not checked in this run, so zotero_import.ris may contain items that "
                  "are already in the library.")
    if is_zotero and attach.exists():
        print(f"PDFs to attach to existing Zotero items: {attach}")
    n_abs = sum(1 for r in recs if status.get(r["id"], {}).get("status") == "abstract-only")
    if n_abs:
        print(f"{n_abs} conference/meeting abstract(s) not looked for (record_format = abstract-only).")
    if zot is not None and zot.dups:
        print(f"\nZotero has duplicate items for {len(zot.dups)} paper(s) - merge them in Zotero under "
              "Duplicate Items (all were checked for a PDF):")
        for rid, keys in zot.dups.items():
            print(f"  {by_id[rid].get('title', '')[:70]}: {', '.join(keys)}")
    if orphans:
        print(f"\n{len(orphans)} PDF(s) saved by this script now have a second copy made by Zotero. The script's "
              "copies are not linked to any Zotero item; check and delete them yourself:")
        for r, mine, theirs in orphans:
            print(f"  {mine}\n      (Zotero's copy: {theirs})")
    print(f"Status: {status_path}  ({datetime.now():%Y-%m-%d %H:%M})")


if __name__ == "__main__":
    main()
