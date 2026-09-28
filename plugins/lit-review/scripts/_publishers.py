"""Direct PDF links by publisher (from the DOI prefix), plus the library proxy prefix.

Used for links the USER opens in their browser (open_papers.py, missing_pdfs.md) - the
scripts never download from these publisher URLs themselves.

The patterns were written from publishers' public URL conventions and have NOT been checked
against real papers for this version; publishers change them. Anything that does not
match falls back to the DOI link, which always works. Report a pattern that fails so it
can be fixed here.
"""

from __future__ import annotations

from urllib.parse import quote

# (DOI prefix, publisher, URL template with {doi})
PATTERNS = [
    ("10.1002/", "Wiley", "https://onlinelibrary.wiley.com/doi/pdfdirect/{doi}"),
    ("10.1111/", "Wiley", "https://onlinelibrary.wiley.com/doi/pdfdirect/{doi}"),
    ("10.1007/", "Springer", "https://link.springer.com/content/pdf/{doi}.pdf"),
    ("10.1080/", "Taylor & Francis", "https://www.tandfonline.com/doi/pdf/{doi}"),
    ("10.1177/", "SAGE", "https://journals.sagepub.com/doi/pdf/{doi}"),
    ("10.1145/", "ACM", "https://dl.acm.org/doi/pdf/{doi}"),
]


def direct_pdf(doi: str) -> tuple[str, str] | None:
    """(url, publisher) of the publisher's direct PDF link, or None."""
    d = (doi or "").strip().lower()
    for prefix, pub, tmpl in PATTERNS:
        if d.startswith(prefix):
            return tmpl.format(doi=d), pub
    return None


def with_proxy(url: str, prefix: str) -> str:
    """Route a link through a library proxy prefix such as https://<proxy>/login?url= ."""
    return f"{prefix}{url}" if prefix else url


def links(rec: dict, proxy_prefix: str = "") -> dict:
    """{'doi': ..., 'direct': ..., 'publisher': ..., 'fallback': ...} for one record."""
    doi = (rec.get("doi") or "").strip()
    out = {"doi": "", "direct": "", "publisher": "", "fallback": ""}
    if doi:
        out["doi"] = with_proxy(f"https://doi.org/{doi}", proxy_prefix)
        d = direct_pdf(doi)
        if d:
            out["direct"], out["publisher"] = with_proxy(d[0], proxy_prefix), d[1]
    elif rec.get("pmid"):
        out["fallback"] = f"https://pubmed.ncbi.nlm.nih.gov/{rec['pmid']}/"
    else:
        out["fallback"] = f"https://scholar.google.com/scholar?q={quote(rec.get('title', ''))}"
    return out


def best(rec: dict, proxy_prefix: str = "", direct: bool = True) -> str:
    lk = links(rec, proxy_prefix)
    return (lk["direct"] if direct and lk["direct"] else "") or lk["doi"] or lk["fallback"]
