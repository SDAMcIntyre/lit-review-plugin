# Internal check-in points

These decide WHEN Claude pauses to show the user the situation. They are not limits and are not shown to the user as targets. Once the user has reacted to a real number, their reaction replaces these values for that project (log it in the protocol's volume log).

| Check-in | Rapid review | Narrative / scoping | Systematic |
|---|---|---|---|
| Hits in one query | > 1,000 | > 1,500 | > 5,000 (split by year to download) |
| Estimated corpus after de-duplication | > 800 | > 1,500 | > 5,000 |
| Remaining abstract screening | > 10 batches | > 25 batches | report only |
| Core papers (shortlist) | > 30 | > 60 | report only |
| Full summaries | > 20 | > 40 | report only |

Technical defaults Claude sets without asking (mention in passing, log in the protocol):

- Batch sizes: 150 titles, 40 abstracts. Precision sample: 50 records per large query. Category sample: 200 titles to derive categories, 20 per category to estimate relevance.
- Overlap estimate before de-duplication: 0.35 biomedical, 0.2 engineering/HCI.
- Stopping rule (not for systematic reviews): last 3 batches with no core paper, at least 100 records, plus one random check batch with no core paper.
- QC: 40 records re-screened blind; recalibrate if Cohen's kappa < 0.6.
- Parallel helpers: up to 4 at a time.

Effort guide for translating counts: one session handles roughly 10-20 abstract batches or 20-40 title batches. Always say it is approximate.
