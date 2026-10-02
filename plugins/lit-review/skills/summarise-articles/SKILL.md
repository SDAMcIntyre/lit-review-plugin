---
name: summarise-articles
description: Reads full-text PDFs (or abstracts when no PDF exists) and writes a structured, bottom-line-first summary of each article focused on the review's research question - separating what the data show from what the authors conclude and from Claude's own assessment, spelling out abbreviations and briefly explaining methods (with a shared glossary) - then compiles an evidence table, an index and one combined file grouped by claim. Use when the user says "summarise the articles", "summarise each paper", "extract data from the PDFs", "make an evidence table", "data extraction", or "what does each paper say about my question".
---

# Summarise articles against the research question

Inputs:

- `lit-review/protocol.md` (question, summary focus, claims)
- `lit-review/shortlist.csv` (with `fulltext_score` after appraise-evidence)
- `lit-review/text/<id>.txt`
- `lit-review/claims.json` + `claim_links.csv` when present

Outputs:

- `lit-review/summaries/<id>.md`
- `lit-review/glossary.md`
- `lit-review/summaries/INDEX.md` and `lit-review/summaries/ALL.md`
- `lit-review/evidence_table.csv`

Scripts: the project copy in `lit-review/scripts/` (if missing or outdated, copy it as described in the setup-keys skill, "Scripts in the project"). These steps are offline and need no keys, so Claude runs them itself.

If the appraise-evidence step has not been done, recommend it first. Without it, summaries rest on the abstract score and are not grouped by claim. If the user wants to go straight on, extract the text as in appraise-evidence step 1.

## 1. Set the extraction frame

Read the research question, the "Summary focus" and the claims in `protocol.md`. If no focus is defined, draft the extraction fields for this question yourself (e.g. device/intervention, mechanism, population, dose, outcomes, effect, design implications). Write the first summary with them, and show it as the example to react to - "add or drop any fields?" - rather than asking about fields in the abstract. Use the same fields for every article.

Which papers and at what depth:
- `fulltext_score` 3: full summary.
- `fulltext_score` 2: full or short, by volume.
- `fulltext_score` 1: none, unless the user asked for them.

Without full-text scores, use the abstract `score`. A record with no PDF is summarised from its abstract in corpus.csv, with `source: abstract only`.

## 2. Write one summary per article

Use `references/summary-template.md`. Principles:

- **Bottom line up front.** The summary opens with the one- or two-sentence takeaway for the question: what was found, how strong the evidence is, and why it matters. Then the key results, then methods and details, then limitations and background. Each section also opens with its own main point.
- **Three voices, kept apart.**
  - *What the data show*: design, n, measures, results with numbers.
  - *What the authors conclude*: their interpretation, reported as theirs, with overreaching claims labelled "[beyond the data: ...]" or "[speculative: ...]".
  - *Assessment*: Claude's own judgement - strength, comparison with other papers on the same claim (from `claim_links.csv`), and the limitations that matter.
- **Abbreviations and terms.** Spell out every abbreviation at its first use in each summary, since each summary may be read on its own ("visual analogue scale (VAS)"). Give a specialist term a few-word plain definition where it first appears.
- **Methods, briefly.** When a named method, instrument, measure, device part or analysis appears, say what it is for and why it matters here. Fold it into the sentence that introduces it, or add one extra sentence at most. The user can ask for more.
- **Glossary for repeated methods.** Methods, measures and terms that come up in more than one paper go in `lit-review/glossary.md`: one to three sentences each, what it is and what it is for (format in the template). Summaries then use only the short in-sentence version. Add entries as you go, and keep definitions consistent with the glossary.
- **Accuracy.** Never invent numbers; write "not reported" when absent. Quote sparingly (a sentence at most) and give page or section references for key facts so the user can verify.

Keep each full summary to about 250-400 words.

**Volume.** If the number of articles passes the summaries check-in point, propose a split with numbers (manage-volume option G) - e.g. "18 full summaries for the papers that test a device on people with pain, 34 short extractions for the rest". Choose the full ones by `fulltext_score`, then claim strength and contribution (papers with contribution 1 are good candidates for short extractions), then priority. Short extractions: the same front matter, the bottom line and one assessment sentence, `depth: short`. They can be upgraded later.

For more than ~10 articles, work in batches with a one-line progress update. If the user has agreed to parallel helpers in this project (or agrees when you propose it with the count), give each subagent:
- the research question, the summary focus, the claims
- the template, the current glossary
- the article's claim links
- one to three articles' text (in the prompt, unless the subagent can read the project files)

Ask it to return the finished Markdown and any new glossary entries; write the files yourself. Check two helper summaries against the PDF yourself before compiling.

## 3. Compile

`python3 lit-review/scripts/compile_summaries.py lit-review/summaries --csv lit-review/evidence_table.csv --index lit-review/summaries/INDEX.md --combined lit-review/summaries/ALL.md --glossary lit-review/glossary.md --claims lit-review/claim_links.csv`

(Drop `--claims` when there are no claims yet.) `ALL.md` opens with the glossary, then the summaries grouped by claim with each claim's combined strength. Each article appears in full under the claim where its evidence is strongest, with a pointer under its other claims.

## 4. Synthesis note (brief)

Report in the standard format (manage-volume `references/status-report.md`), bottom line first:
- per claim, the combined strength and the papers that carry it
- contradictions and gaps
- which papers the user should read in full first

Offer a fuller narrative synthesis as a document if they want one, organised by claim.

## 5. Half-page narrative summary

After the compile and the synthesis note, write this without being asked, in this form from the first draft. It covers the whole review; narrow it only if the user asks. Work only from `claims.json` / `claim_links.csv`, `protocol.md` and the summaries in `lit-review/summaries/`; do not reopen the PDFs. State the as-of date and paper counts. Save it as `lit-review/narrative_summary.md` and say where it is.

**Register: scientific, for a specialist reader.** Do not simplify it into a lay-audience piece unless asked; if the user does ask for plain language, keep the author-year citations and the scientific terms. Use no internal labels (C1, C2, claim numbers). State each claim in words and give the evidence for it.

**Length and layout.** About 450-550 words, as plain paragraphs with no bullets or table. Use this order:

1. **Title** that names the question being asked (e.g. "Central construction of inverted-U velocity tuning: what the literature shows"), not the review's internal status.
2. **Framing** (two or three sentences): the phenomenon, the usual explanation, and the alternative being tested.
3. **One short paragraph per claim, strongest first.** Open each with the claim in plain words and its strength ("well established", "consistent across studies", "moderate", "limited"). Follow with the evidence in author-year form (Kuenzel et al., 2015), naming the most direct designs (same-cell recordings, bidirectional manipulation, pathway silencing). Give numbers where a paper has a key one (e.g. 15.4% to 5.8%) and the number of laboratories or papers that agree. Spell out abbreviations at first use (e.g. excitatory/inhibitory (E/I)).
4. **Dissent and exceptions** named with their citation and reason, in the paragraph they qualify, e.g. "Barone et al. (1996) is a partial exception: ...".
5. **Narrowing evidence.** Say where the evidence thins towards the review question: what has not been measured, in which preparation, skin type, speed range or population, and which interpretations are disputed and why.
6. **Closing "Conclusion."** Two sentences: what is established, and what no study has yet tested.

Every sentence must trace to a summary or the claims table; if a number or citation is not there, leave it out.
