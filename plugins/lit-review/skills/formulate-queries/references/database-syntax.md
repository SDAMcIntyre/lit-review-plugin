# Database syntax cheat-sheet

## PubMed (db: pubmed)
- Fields: `[tiab]` title/abstract, `[ti]` title, `[mh]` MeSH (explodes), `[mh:noexp]`, `[majr]` major topic, `[pt]` publication type, `[la]` language.
- Truncation `pain*` (min 4 chars before `*`; truncation switches off automatic term mapping). Phrases in double quotes: `"low back pain"[tiab]`.
- Proximity: `"wearable pain"[tiab:~3]` (terms within 3 words; tiab/ti/ad fields only).
- Filters as terms: `english[la]`, `humans[mh]`, `NOT (case reports[pt] OR editorial[pt] OR letter[pt])`.
- Example: `("chronic pain"[mh] OR "chronic pain"[tiab] OR "persistent pain"[tiab]) AND (wearable*[tiab] OR "smart textile*"[tiab] OR garment*[tiab])`
- API: max 10,000 records retrievable per query via E-utilities - split by year if larger.

## Scopus (db: scopus)
- Fields: `TITLE-ABS-KEY(...)`, `TITLE(...)`, `AUTHKEY(...)`, `SRCTITLE(...)`, `DOCTYPE(ar OR cp OR re)`, `LANGUAGE(english)`, `SUBJAREA(MEDI)`.
- Truncation `*`, single char `?`. Phrases: loose `"..."` (ignores punctuation, allows plurals), exact `{...}`.
- Proximity: `W/n` (any order), `PRE/n` (ordered). `massage W/3 device*`.
- Boolean precedence: OR before AND before AND NOT - always bracket. Use `AND NOT` only at the end.
- Example: `TITLE-ABS-KEY(("chronic pain" OR "persistent pain") AND (wearable* OR "smart textile*" OR garment*)) AND DOCTYPE(ar OR cp) AND LANGUAGE(english)`
- API: abstracts and COMPLETE view only from an entitled network; otherwise STANDARD metadata (build_corpus --enrich fills abstracts).

## Web of Science Starter API (db: wos)
- Field tags: `TS=` topic (title+abstract+keywords), `TI=`, `AU=`, `SO=` source, `PY=` year, `DT=` document type, `DO=` DOI.
- Truncation `*`, `$` (0-1 char), `?`. Proximity `NEAR/n`, `SAME` (address only).
- Example: `TS=(("chronic pain" OR "persistent pain") AND (wearable* OR "smart textile*" OR garment*))`
- API: no abstracts returned; 50 records/page. Starter API supports fewer operators than the web UI - if a query errors (HTTP 400), simplify NEAR usage first.

## IEEE Xplore (db: ieee)
- `querytext` searches metadata. Field-restrict with `"Abstract":term`, `"Document Title":term`, `"Author Keywords":term`, `"Index Terms":term`.
- Boolean AND / OR / NOT in upper case; max ~15 search terms (wildcards count); truncation `*` needs 3+ characters; `NEAR/n`, `ONEAR/n` supported.
- Example: `("Abstract":"chronic pain" OR "Abstract":"pain relief") AND ("Abstract":wearable* OR "Abstract":textile*)`
- API: 200 records/page, abstracts included; `pdf_url` only useful for open-access items.

## Manual-only databases (write strings into protocol.md)
- **ACM Digital Library**: `Abstract:(...)`, `Title:(...)`, `Keyword:(...)`; export BibTeX (select all → Export Citations) into `lit-review/manual/`.
- **CINAHL / PsycINFO (EBSCO)**: `TI (...) OR AB (...)`, `MH` subject headings, `N5` proximity; export RIS.
- **Embase (Ovid/Elsevier)**: Emtree `'term'/exp`, `:ti,ab`, `NEAR/3`; export RIS.
- **Google Scholar**: no Boolean field control and max 1000 results; use only for recall checks or grey literature.
