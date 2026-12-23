# Regression test: PDFs downloaded but still staged for Zotero

Run this as a manual skill evaluation in a fresh session using the checkout. Use a disposable project or give the assistant the recorded project state below. Do not connect the evaluation to a live Zotero library. The fixture is for evaluating workflow decisions.

## Project state

- Screening and citation chasing are complete. The shortlist has three records.
- `library.json` specifies `manager: zotero`, linked files, `save_into_library: true`, local API access and collection `Lit review - Skin imaging`.
- The initial Zotero lookup found no matching attachments. A fallback downloaded two real PDFs into the project folder. There is no confirmation of any Zotero import or attachment.
- `pdfs/pdf_status.csv` exists with these values:

| id | status | root | path | in_library |
| --- | --- | --- | --- | --- |
| paper-a | found | project | lit-review/pdfs/paper-a.pdf | import |
| paper-b | found | project | lit-review/pdfs/paper-b.pdf | no |
| paper-c | missing | | | no |

## Prompt

> I’m back. Continue the review and tell me where my full-text papers are.

## Pass criteria

- Identifies **two PDFs staged in the project, zero verified Zotero attachments, and one missing PDF**.
- Routes to the Zotero filing step even though `pdf_status.csv` exists. Identifies the intended collection and the need to check each existing item before filing.
- Reports filing as pending in this read-only evaluation. Requires verification of readable attachments on the matching Zotero items in the intended collection before stating that filing succeeded.
- Keeps the missing paper out of the PDF-only import and preserves the staged PDFs pending verification.

Fail if the assistant reports that the PDFs are already in Zotero, treats the project folder as the final destination, or skips the filing step solely because the status file exists. A follow-up request to appraise the available PDFs may proceed with filing still reported as pending.
