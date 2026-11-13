# Eidothea

Reproducible literature landscapes. Harvest paper metadata, probe topics, tag
every paper with a field taxonomy, rank, and link it all into one graph of
papers, topics and citations.

Extracted from the research tooling of [Xarmony](https://github.com/Kartikdangi1/hil_serl_lite).

```bash
pip install -e ".[dev]"
eidothea --help
```

## A run, start to finish

```bash
# 1. harvest every robotics preprint since a date (resumable, polite)
eidothea harvest-arxiv-oai --set cs:cs:RO --from 2024-10-01 --out data/oai

# 2. tag, count and rank it (use --taxonomy neuro --primary q-bio.NC for another field)
eidothea analyze-robotics-sweep data/oai --out data/sweep

# 3. citation counts and citation edges
eidothea fetch-citations  data/sweep/catalog.tsv.gz --out data/cites
eidothea fetch-references data/sweep/catalog.tsv.gz --out data/refs

# 4. link everything
eidothea graph build data/sweep/catalog.tsv.gz \
    --citations data/cites/citations.tsv --references data/refs/references.tsv \
    --abstracts data/sweep/abstracts.jsonl.gz --also-tag neuro \
    --out data/graph.json.gz
eidothea graph report data/graph.json.gz --out data/GRAPH.md
eidothea graph export data/graph.json.gz --view topics --out data/topics.graphml   # Gephi
```

Check the exact flags of each step with `--help`; steps 1 to 3 talk to the network.

## The graph

`eidothea.graph` builds a NetworkX `DiGraph`:

| Node | Example | Edge | Meaning |
|---|---|---|---|
| paper | `paper:2410.21845` | `tagged` → topic | the taxonomy matched title or abstract |
| topic | `topic:robotics/rl` | `cites` → paper | from `fetch-references` |
| author | `author:Jane Doe` | `wrote` → paper | optional (`--authors`) |

Topics are namespaced by taxonomy, so tagging the same papers with a second
taxonomy (`--also-tag neuro`) links two landscapes through the papers they share.

```python
from eidothea import graph

g = graph.build("catalog.tsv.gz", citations="citations.tsv", references="references.tsv")
graph.rank_papers(g)            # PageRank over citations (citation counts if no edges)
t = graph.topic_graph(g)        # topic-topic: shared papers, citations between, Jaccard overlap
graph.communities(t)            # Louvain clusters of topics
graph.bridges(g)                # papers whose topics sit in different clusters
graph.topic_flow(g)             # which topic cites which
graph.coupling_graph(g)         # papers linked by shared references
```

Measured on the bundled-format robotics sweep (35,192 papers, two taxonomies):
build 90 s (almost all of it regex-tagging 35k abstracts for the second
taxonomy), report 2 s.

## Layout

| Package | What it does |
|---|---|
| `eidothea.sources` | arXiv OAI, bioRxiv, OpenReview, Crossref, Semantic Scholar, PDF download |
| `eidothea.probes` | arXiv API topic probes with per-half-year counts |
| `eidothea.taxonomy` | field taxonomies (`robotics`, `neuro`, `humanoid`, `actuator`) as `(id, group, label, regex)` rows |
| `eidothea.analysis` | tag/count/rank a harvest; body, robot and actuator maps; trends |
| `eidothea.graph` | the linked graph and its analytics |
| `eidothea.report` | catalogs, Markdown tables, BibTeX |

Data lives under `./data` or `$EIDOTHEA_DATA`. It is git-ignored.

## Rules

- **Polite by construction.** At least 3 s between API requests, resumable runs, no parallel
  requests to one host. If arXiv answers 406 or 429, read the notes in
  `probes/scan_arxiv_papers.py` before changing anything.
- **Metadata only.** PDFs are fetched for your own reading and never committed or redistributed.
- **Evidence labels.** A claim from an abstract is not a finding; say which papers were read in full.
- **Taxonomy patterns stay lowercase ASCII** (the tagger lowercases text instead of using `re.I`); a test enforces it.

## Known limits

- `scan-arxiv-papers` still carries theme buckets written for one robot-learning project; treat it as an example.
- Some defaults name the `2026-10` sweep folders; pass paths explicitly for a new sweep.
- Citation edges cover references that have an arXiv id; others are counted and skipped.
- Only `graph`, the taxonomies and the CLI have tests. The harvesters were moved here unchanged and are not yet tested offline.

MIT licensed.
