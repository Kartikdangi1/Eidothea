---
name: literature-scan
description: Scan arXiv for neuroscience, brain-inspired efficiency, creativity and reasoning papers and turn them into ranked, repo-specific transfer ideas for making xarmony's networks cheaper or better. Use when asked to refresh or extend the brain/neuroscience, creativity or reasoning literature, find efficiency ideas from how brains compute, or add a new probe to that scan.
---

> Moved here from Xarmony, where it was written. Steps that map a paper to a file or flag in
> `xarmony/` are that project's use of the loop; for another project, map to your own code.
> File names under `data/` follow the `2026-10` sweep; pass explicit paths for a new one.


# neuro-literature-scan

The repo's robotics literature workflow (`scan_arxiv_topics.py` -> `build_literature_catalog.py` ->
prose in `data/`) pointed at a different question: *what do we know about how brains compute
cheaply, create and reason that could make our small CPU-trained flow-policy / chunk-critic networks
more efficient?* This is the same loop with three changes: the probes are neuroscience and cognition
terms (always paired with a machine-learning term), the score rewards efficiency evidence, and every
paper that makes the shortlist must be mapped to a concrete place in this repo.

## The loop

1. **Scan.** `eidothea scan-arxiv-neuro --out /tmp/api/neuro`
   Runs `PROBES` (groups `eff_`, `cre_`, `rea_`, `bri_`) against the arXiv API: per-half-year counts
   plus the top 100 relevance-ranked abstracts each. At least 3.5 s between requests, resumable (a
   finished probe is skipped), about 15 minutes for 41 probes. If arXiv answers 406 or 429 see the
   PERFORMANCE NOTES in `scan_arxiv_papers.py` before changing anything.
2. **Triage.** `eidothea build-neuro-catalog /tmp/api/neuro`
   Writes `data/neuro_catalog_2026-10.tsv` (every paper once, scored) and
   `data/papers/neuro_sweep_2026-10/` (`topic_counts.json`, `topic_probes.jsonl.gz` with
   abstracts, `probe_tables.md` with growth per probe and the top papers of each).
3. **Read.** Take the top papers per probe from `probe_tables.md`, then read the abstracts (and the full text
   for anything that goes on the shortlist). Label every claim with the evidence labels used in
   `ROBOTICS_LANDSCAPE.md`: `[F]` full text read, `[A]` abstract only, `[S]` computed from the scan,
   `[R]` checked in this repo. An abstract-only claim is never written as a finding.
4. **Map.** For each shortlisted idea answer four questions in `NEURO_INSPIRED_EFFICIENCY.md`:
   what is the mechanism, what does the paper actually measure, which file/flag in `xarmony/` it
   would touch, and what experiment (arm, metric, seed count) would falsify it. Reject ideas that need
   hardware we do not have (spiking chips) unless a software gain is reported on its own.
5. **Record.** Add the verdict to the document, regenerate the catalog, commit TSV, tables and script
   changes together.

## The whole-field map

The probes sample the field by topic. For the denominator, `data/NEUROSCIENCE_LANDSCAPE.md` maps
every neuroscience preprint on arXiv (`harvest_arxiv_oai.py` for `q-bio.NC` and `cs.NE`,
`scan_arxiv_monthly.py` for a keyword sweep of the other categories) and on bioRxiv (`harvest_biorxiv.py`),
tags them with `neuro_taxonomy.py` through `analyze_robotics_sweep.py --taxonomy neuro_taxonomy`, and saves
catalogs and abstracts in `papers/neuro_sweep_2026-10/`. To pull a reading list for a topic, filter the
catalog by tag and read the abstracts in `abstracts.jsonl.gz`. To change what a tag means, edit the regex in
`neuro_taxonomy.py` and rerun the analysis (no re-harvest). Remember that arXiv holds only a thin slice of
cell-level and systems neuroscience; most of it is on bioRxiv.

## Adding a probe

Add a line to `PROBES` in `scan_arxiv_neuro.py`. Name it `<group>_<topic>`; the group prefix decides
which table it lands in. Keep the neuroscience term and a model/network/agent term in the same query:
`NET` is a ready-made machine-learning clause. Run it alone with `--only <name>`.

## Guardrails

- Counts are for triage, not for claims: arXiv relevance ranking and keyword queries both miss papers.
- Brain-inspired is not evidence of efficiency. Only a measured cost or sample-efficiency number counts,
  and only against a fair baseline.
- Creativity and reasoning results in language models transfer to this repo only through a mechanism
  (exploration, test-time compute allocation, diversity of sampled chunks), never by analogy alone.
- Do not commit PDFs (`data/papers/pdfs/` is gitignored).
