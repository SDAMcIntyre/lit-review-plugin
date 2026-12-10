# Where each key comes from

| Variable | Service | How to get it | Notes |
|---|---|---|---|
| `EMAIL` | PubMed, CrossRef, OpenAlex, Unpaywall | your institutional email | Required. Puts requests in the "polite pool"; Unpaywall needs nothing else. |
| `NCBI_API_KEY` | PubMed E-utilities | ncbi.nlm.nih.gov → sign in → Account settings → API Key Management | Optional but raises the limit from 3 to 10 requests/s. |
| `ELSEVIER_API_KEY` | Scopus search, ScienceDirect full text | dev.elsevier.com → "I want an API key" | Full results (abstracts, COMPLETE view) and full-text PDFs only from an entitled IP (campus/VPN) or with an institutional token. |
| `ELSEVIER_INSTTOKEN` | Scopus / ScienceDirect off campus | ask the library or Elsevier integration support | Optional. Keep it as secret as the key. |
| `WOS_API_KEY` | Web of Science Starter API | developer.clarivate.com → Starter API → subscribe | Metadata only; no abstracts. |
| `IEEE_API_KEY` | IEEE Xplore metadata | developer.ieee.org → register an application | Metadata + abstracts; PDFs only for open-access articles. |
| `OPENALEX_API_KEY` | OpenAlex | openalex.org → account → API key | Optional; higher limits. |
| `ZOTERO_API_KEY` | Zotero Web API | zotero.org/settings/keys → Create new private key → "Allow library access" (read-only is enough) | Optional: Zotero's local API (Zotero 7, while Zotero runs) needs no key - see the setup-library skill. Stored PDFs on your computer are found through the library settings, not the key file. |
| `ZOTERO_USER_ID` | Zotero | shown on zotero.org/settings/keys ("Your userID for use in API calls") | Numeric. |
| `ZOTERO_GROUP_ID` | Zotero group library | number in the group's URL | Optional - use instead of the user library. |

Folder locations (Zotero storage, linked-files folder, other PDF folders) are not keys: they are
found or asked during library setup and stored per project in `lit-review/library.json`.

## Network
The scripts use the network available to the code session or terminal running them. Use a session with access to your institutional network or VPN when a database requires it.
Scopus, Web of Science and Elsevier full text usually need the campus network or VPN.
If your computer sits behind a restrictive firewall, these domains must be reachable:
eutils.ncbi.nlm.nih.gov, api.elsevier.com, api.clarivate.com, ieeexploreapi.ieee.org,
api.zotero.org, api.unpaywall.org, api.openalex.org, api.crossref.org, www.ebi.ac.uk,
europepmc.org, plus the publisher/repository hosts that open-access links point to.
Zotero's local API runs on your own computer (localhost:23119).
