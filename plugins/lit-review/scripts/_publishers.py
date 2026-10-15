"""Direct PDF links by publisher (from the DOI prefix), plus the library proxy prefix.

Used for links the USER opens in their browser (open_papers.py, missing_pdfs.md) - the
scripts never download from these publisher URLs themselves.

Patterns marked verified were confirmed by a user on real papers (date given); the others come
from publishers' public URL conventions and are unverified. Publishers change them. Anything
that does not match falls back to the DOI link, which always works. Report a pattern that
fails so it can be fixed here.

ScienceDirect links need the article's PII, which is not part of a modern DOI: it comes from
Crossref (`alternative-id`), looked up once per DOI and cached (crossref_pii / fill_pii).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote

# (DOI prefix, publisher, URL template with {doi}, verified)
PATTERNS = [
    ("10.1007/", "Springer", "https://link.springer.com/content/pdf/{doi}.pdf", "2026-10-16"),
    ("10.1073/", "PNAS", "https://www.pnas.org/doi/pdf/{doi}", "2026-10-16"),
    ("10.1080/", "Taylor & Francis", "https://www.tandfonline.com/doi/pdf/{doi}", ""),
    ("10.1177/", "SAGE", "https://journals.sagepub.com/doi/pdf/{doi}", ""),
    ("10.1145/", "ACM", "https://dl.acm.org/doi/pdf/{doi}", ""),
    # Wiley: /doi/pdfdirect/ failed on a real paper (2026-10-16), /doi/pdf/ not confirmed - DOI link only
]
SCIENCEDIRECT = "https://www.sciencedirect.com/science/article/pii/{pii}/pdfft"   # verified 2026-10-16

# Journals that moved away from their DOI's publisher: no direct link; a hint for the user instead
LWW_HINT = ("Wolters Kluwer page: on the article page, change /fulltext/ to /pdf/ in the address bar "
            "for the PDF")
MOVED = [
    (("10.1016/j.pain", "10.1016/s0304-3959", "10.1016/0304-3959"), "Pain (Wolters Kluwer / Ovid)", LWW_HINT),
    (("10.1097/",), "Wolters Kluwer", LWW_HINT),
    (("10.1016/j.ejpain", "10.1053/eujp"), "Eur J Pain (Wiley)", "now on Wiley, not ScienceDirect: use the DOI link"),
    (("10.1093/",), "Oxford", "PDF links are one-time signed links: open the DOI page and use its PDF button"),
]
# Sites where a script or the Zotero Connector is refused (bot protection): the user downloads by hand
BY_HAND = [
    (("10.1152/",), "APS (journals.physiology.org)",
     "Cloudflare blocks the Zotero Connector here: download the PDF in the browser and save it to "
     "Downloads (or drag it into Zotero)"),
]


def _match(doi: str, table) -> tuple[str, str] | None:
    for prefixes, pub, note in table:
        if doi.startswith(prefixes):
            return pub, note
    return None


def direct_pdf(doi: str, pii: str = "") -> tuple[str, str] | None:
    """(url, publisher) of the publisher's direct PDF link, or None."""
    d = (doi or "").strip().lower()
    if _match(d, MOVED) or _match(d, BY_HAND):
        return None
    if d.startswith("10.1016/") and pii:
        return SCIENCEDIRECT.format(pii=pii), "ScienceDirect"
    for prefix, pub, tmpl, _ in PATTERNS:
        if d.startswith(prefix):
            return tmpl.format(doi=d), pub
    return None


def by_hand(doi: str) -> str:
    """Reason the paper must be downloaded by hand (Connector blocked), or ''."""
    m = _match((doi or "").strip().lower(), BY_HAND)
    return f"{m[0]}: {m[1]}" if m else ""


def with_proxy(url: str, prefix: str) -> str:
    """Route a link through a library proxy prefix such as https://<proxy>/login?url= ."""
    return f"{prefix}{url}" if prefix else url


def links(rec: dict, proxy_prefix: str = "", pii: dict | None = None) -> dict:
    """{'doi', 'direct', 'publisher', 'fallback', 'hint', 'by_hand'} for one record.

    pii: {doi: PII} from the Crossref cache (load_pii), for ScienceDirect links."""
    doi = (rec.get("doi") or "").strip()
    out = {"doi": "", "direct": "", "publisher": "", "fallback": "", "hint": "", "by_hand": ""}
    if doi:
        d = doi.lower()
        out["doi"] = with_proxy(f"https://doi.org/{doi}", proxy_prefix)
        dp = direct_pdf(doi, (pii or {}).get(d, ""))
        if dp:
            out["direct"], out["publisher"] = with_proxy(dp[0], proxy_prefix), dp[1]
        moved = _match(d, MOVED)
        if moved:
            out["publisher"], out["hint"] = moved
        hand = _match(d, BY_HAND)
        if hand:
            out["publisher"], out["by_hand"] = hand
    elif rec.get("pmid"):
        out["fallback"] = f"https://pubmed.ncbi.nlm.nih.gov/{rec['pmid']}/"
    else:
        out["fallback"] = f"https://scholar.google.com/scholar?q={quote(rec.get('title', ''))}"
    return out


def best(rec: dict, proxy_prefix: str = "", direct: bool = True, pii: dict | None = None) -> str:
    lk = links(rec, proxy_prefix, pii)
    return (lk["direct"] if direct and lk["direct"] else "") or lk["doi"] or lk["fallback"]


def publisher(rec: dict) -> str:
    """Publisher name for grouping (DOI prefix based); '' when unknown."""
    d = (rec.get("doi") or "").strip().lower()
    for table in (MOVED, BY_HAND):
        m = _match(d, table)
        if m:
            return m[0]
    if d.startswith("10.1016/"):
        return "ScienceDirect"
    for prefix, pub, _, _ in PATTERNS:
        if d.startswith(prefix):
            return pub
    if d.startswith(("10.1002/", "10.1111/")):
        return "Wiley"
    return d.split("/")[0] if d else ""


# ------------------------------------------------------------------ ScienceDirect PII (Crossref)
def load_pii(cache: Path) -> dict:
    """{doi: PII or ''} from the cache file ('' = Crossref has no PII, e.g. a journal that moved)."""
    return json.loads(cache.read_text()) if cache.exists() else {}


def crossref_pii(doi: str, session, params: dict | None = None) -> str | None:
    """PII from Crossref's alternative-id or link fields; '' if none; None on a network/server error."""
    try:
        r = session.get(f"https://api.crossref.org/works/{quote(doi)}", params=params or {}, timeout=30)
    except Exception:  # noqa: BLE001 - unreachable: asked again next run
        return None
    if r.status_code == 404:
        return ""
    if r.status_code != 200:
        return None
    m = r.json().get("message", {})
    for v in m.get("alternative-id") or []:
        if re.fullmatch(r"S?[0-9X]{16}", v.strip().upper()):
            return v.strip().upper()
    for lk in m.get("link") or []:
        h = re.search(r"PII:(S?[0-9X]{16})", lk.get("URL", ""), re.I)
        if h:
            return h.group(1).upper()
    return ""


def fill_pii(recs: list[dict], cache: Path, session, params: dict | None = None) -> dict:
    """Look up the PII of each 10.1016 DOI not cached yet (moved journals skipped); returns the cache."""
    pii = load_pii(cache)
    todo = [d for d in {(r.get("doi") or "").strip().lower() for r in recs}
            if d.startswith("10.1016/") and d not in pii and not _match(d, MOVED)]
    for d in todo:
        v = crossref_pii(d, session, params)
        if v is not None:
            pii[d] = v
    if todo:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(pii, indent=0, sort_keys=True))
    return pii
