---
name: literature-scan
description: Run or extend an Eidothea probe scan (robot learning, humanoids, legged running, climbing, ML-to-robotics transfer, neuroscience, uncertainty and white-box ML, differentiable physics, virtual patients, or a new field) and turn it into a ranked, evidence-labelled reading list. Use when asked to refresh a literature scan, add a probe or a probe set, map a field with a taxonomy, or find what recent papers say about a question.
---

# literature-scan

Eidothea answers two kinds of question. Pick the route first.

* **"What is in this field?"** Map the whole field: `harvest-arxiv-oai` (or `harvest-biorxiv`), then
  `analyze-sweep --taxonomy <field>`. Taxonomies are in `src/eidothea/taxonomy/`.
* **"What do we know about X?"** Follow focused questions: run a probe set from
  `src/eidothea/probes/sets/` (listed in `sets.BUILTIN`), or add one. `--only sim_` runs one group.

## The loop

1. **Scan.**
   `eidothea scan-arxiv-topics --set <set> --out data/scans/<set>` gives counts per half-year and the
   most relevant papers per probe (about 20 s a probe). `eidothea scan-arxiv-recent --set <set> --out ...`
   gives every new paper instead; rerun it later to fetch only what is new. Both resume after a stop.
   Requests are at least 3.5 s apart. If arXiv keeps answering 406 or 429, stop and retry later
   (see `src/eidothea/arxiv.py`); do not lower the pacing.
2. **Triage.** `eidothea build-catalog data/scans/<set>` writes `catalog.tsv` (every paper, scored),
   `tables.md` (growth per probe, top papers each) and `papers.jsonl.gz` (abstracts).
   `eidothea trend-counts` compares the first and last six months.
3. **Read.** Get the full text and summaries of the shortlist, not just abstracts:
   `eidothea fetch-fulltext --scan <scan>` then `eidothea summarize` (evidence cards; with
   `EIDOTHEA_LLM_URL`/`EIDOTHEA_LLM_MODEL` also verified model summaries), and
   `build-catalog <scan> --summaries data/summaries`. Label every claim:
   `[V]` from a verified summary (quote and numbers checked against the full text), `[F]` full text
   read, `[A]` abstract only, `[S]` computed from the scan, `[R]` checked in the user's own code or
   data. An abstract-only claim is never written as a finding, and a `[V]` claim that drives a
   decision still gets its paper read.
4. **Map.** For each shortlisted idea, answer: what is the mechanism, what does the paper actually
   measure (against which baseline), where would it apply in the user's project, and what experiment
   would falsify it there. Ask the user where that write-up should live.
   To graph a scan, `eidothea scan-to-sweep <scan> --taxonomy <field> --out data/sweeps/<field>`, then
   `fetch-citations` and `graph build`.
5. **Record.** Keep scans and catalogs in `data/` (git-ignored). Commit only code: new probes,
   sets or taxonomy changes.

## Adding a probe or a set

* A probe is one line in a set's `PROBES`: `"<group>_<topic>": '<arXiv query>'`. Keep the topic term
  and a method term in the same query (`neuro.NET` is a ready-made machine-learning clause), so
  off-topic papers do not drown the counts. Run it alone with `--only <name>`.
* A new set is a module in `src/eidothea/probes/sets/` with `PROBES`, and optionally `GROUPS`,
  `THEMES` (catalog scoring) and `TRENDS`; add it to `sets.BUILTIN`. `tests/test_probes.py` checks it.
* A taxonomy change is a regex edit in `src/eidothea/taxonomy/`; rerun `analyze-sweep` on the saved
  records, no new harvest needed. Patterns stay lowercase ASCII.

## Guardrails

- Counts are for triage, not for claims: arXiv relevance ranking and keyword queries both miss papers.
- A score is reading priority, not quality.
- "Inspired by X" is not evidence. Only a measured number against a fair baseline counts.
- Most cell-level and systems neuroscience is on bioRxiv, not arXiv.
- Never commit PDFs or harvested data.
