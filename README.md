# Eidothea

[![ci](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml/badge.svg)](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Reproducible literature landscapes. Harvest paper metadata, probe topics, tag every paper with a
field taxonomy, rank, and link it all into one graph of papers, topics and citations.

It ships ready-made definitions for these fields, which you can use as they are or copy for your own:

| Field | Taxonomy (map a whole field) | Probe set (follow focused questions) |
|---|---|---|
| Robotics | `robotics`: every subfield of cs.RO | `robot_learning`: generative policies, action chunking, RL from demonstrations and interventions |
| Humanoids | `humanoid`: by the parts a team builds; `actuator`: joint drives | `humanoid`: whole-body control, loco-manipulation, teleoperation, real-world RL |
| Legged running | `legged_running` | `legged_running`: sim-to-real, tendon and elastic legs, speed, RL recipe, reward design |
| Climbing robots | | `climbing`: many-legged crawlers, wall climbers, steep terrain, minimal actuation |
| ML → robotics | | `ml_transfer`: language-model and general-ML techniques that could transfer to robot policies |
| Neuroscience | `neuro`: the whole field, ion channels to clinical imaging | `neuro`: brain findings on efficiency, creativity and reasoning |
| Uncertainty and white-box ML | `uq_whitebox` | `uq_whitebox`: uncertainty quantification, interpretable and verified replacements, and the bridges |
| Differentiable physics | `physics` | `physics`: interferometer simulation, sparse solvers, adjoints, JAX, and the same math elsewhere |
| Virtual patients | `virtual_patient` | `virtual_patient`: the research behind an AI simulated patient for medical education |

```bash
pip install -e ".[dev]"
eidothea --help
```

Python 3.10+ and `curl` on the path. Data goes to `./data` (or `$EIDOTHEA_DATA`), which is git-ignored.

## Two ways in

**Map a whole field.** Harvest every paper of a category, then tag it with a taxonomy:

```bash
eidothea harvest-arxiv-oai --set cs:cs:RO --from 2024-10-01 --out data/harvest/cs_RO
eidothea analyze-sweep data/harvest/cs_RO/records.jsonl.gz --since 2024-10-01 --out data/sweeps/robotics
eidothea build-landscape-tables data/sweeps/robotics > data/robotics_tables.md
```

Same for neuroscience: harvest `q-bio:q-bio:NC` (and bioRxiv with `harvest-biorxiv`), then
`analyze-sweep --taxonomy neuro --primary q-bio.NC`. `--taxonomy humanoid` or `actuator` re-cuts a
robotics harvest more finely; `body-map`, `robot-map` and `actuator-map` turn sweeps into reading lists.

**Follow a set of questions.** Run a probe set against the arXiv search API:

```bash
eidothea scan-arxiv-topics --set neuro --out data/scans/neuro              # counts per half-year + top papers
eidothea scan-arxiv-recent --set robot_learning --out data/scans/robot_learning   # every new paper; rerun to update
eidothea build-catalog data/scans/neuro        # catalog.tsv, tables.md (growth per probe), papers.jsonl.gz
eidothea trend-counts data/scans/robot_learning
eidothea scan-arxiv-topics --set legged_running --only sim_ rw_ --out data/scans/legged   # one or two groups
```

To graph a probe scan, turn it into a sweep first: `eidothea scan-to-sweep data/scans/physics --taxonomy physics
--out data/sweeps/physics`. For a larger, relevance-capped corpus per query (thousands of papers),
`eidothea harvest-arxiv-queries --set uq_whitebox --out data/harvest/uq` writes a `records.jsonl.gz`
that `analyze-sweep` reads.

## The graph

```bash
eidothea fetch-citations  data/sweeps/robotics/catalog.tsv.gz --out data/cites
eidothea fetch-references data/sweeps/robotics/catalog.tsv.gz --out data/refs
eidothea graph build data/sweeps/robotics/catalog.tsv.gz \
    --citations data/cites/citations.tsv --references data/refs/references.tsv \
    --abstracts data/sweeps/robotics/abstracts.jsonl.gz --also-tag neuro \
    --out data/graph.json.gz
eidothea graph report data/graph.json.gz --out data/GRAPH.md
eidothea graph export data/graph.json.gz --view topics --out data/topics.graphml   # Gephi
```

`eidothea.graph` builds a NetworkX `DiGraph`:

| Node | Example | Edge | Meaning |
|---|---|---|---|
| paper | `paper:2410.21845` | `tagged` → topic | the taxonomy matched title or abstract |
| topic | `topic:robotics/rl` | `cites` → paper | from `fetch-references` |
| author | `author:Jane Doe` | `wrote` → paper | optional (`--authors`) |

Topics are namespaced by taxonomy, so tagging the same papers with a second taxonomy
(`--also-tag neuro`) links two landscapes through the papers they share.

```python
from eidothea import graph

g = graph.build("catalog.tsv.gz", citations="citations.tsv", references="references.tsv")
graph.rank_papers(g)            # PageRank over citations (citation counts if no edges)
t = graph.topic_graph(g)        # topic-topic: shared papers, citations between, Jaccard overlap
graph.communities(t)            # Louvain clusters of topics
graph.bridges(g)                # papers whose topics sit in different clusters
graph.group_bridges(g, "A uncertainty", "B white box")  # papers carrying a topic from each group
graph.topic_flow(g)             # which topic cites which
graph.coupling_graph(g)         # papers linked by shared references
```

On a robotics sweep of 35,192 papers with two taxonomies: build 90 s (almost all of it
regex-tagging abstracts for the second taxonomy), report 2 s.

## Landscapes

Write-ups built with Eidothea, with the commands that reproduce them:

- [Uncertainty quantification and black-box-to-white-box methods](docs/landscapes/UNCERTAINTY_AND_WHITE_BOX.md)
  (2026-12, 11,671 papers, `uq_whitebox`)

## Layout

| Package | What it does |
|---|---|
| `eidothea.sources` | arXiv OAI, bioRxiv, OpenReview, Crossref, Semantic Scholar, PDF download |
| `eidothea.taxonomy` | field taxonomies as `(id, group, label, regex)` rows |
| `eidothea.probes` | the probe engines; `probes.sets` holds one module of named queries per field |
| `eidothea.analysis` | tag, count and rank a harvest; body, robot and actuator maps; trends |
| `eidothea.graph` | the linked graph and its analytics |
| `eidothea.report` | catalogs, Markdown tables, BibTeX |
| `eidothea.arxiv` | the shared, rate-limited arXiv client |

### Adding a field

* **Taxonomy:** a module with `SUBFIELDS = [(id, group, label, regex), ...]` plus `tag` and
  `tag_title` (copy `taxonomy/robotics_taxonomy.py`). Patterns are lowercase ASCII.
* **Probe set:** a module with `PROBES = {name: arXiv query}`, and optionally `GROUPS`, `THEMES`
  (catalog scoring) and `TRENDS` (see `probes/sets/__init__.py`).

Built-in names go in `eidothea/taxonomy/` or `eidothea/probes/sets/`; anything importable works
when passed as a dotted path (`--set mypkg.my_probes`).

## Rules

- **Polite by construction.** At least 3 s between arXiv requests, resumable runs, no parallel
  requests to one host. Set `EIDOTHEA_CONTACT` to put a contact in the User-Agent. If arXiv answers
  406 or 429 repeatedly, stop and retry later: see `eidothea/arxiv.py`.
- **Metadata only.** PDFs are fetched for your own reading and never committed or redistributed.
  See [Data and terms of use](#data-and-terms-of-use).
- **Evidence labels.** Counts and scores are triage. A claim from an abstract is not a finding;
  say which papers were read in full.
- **Taxonomy patterns stay lowercase ASCII** (the tagger lowercases text instead of using `re.I`); a test enforces it.

## Known limits

- Counts are keyword matches: arXiv relevance ranking and keyword queries both miss papers.
- Some probe words are ambiguous ("spider" is also a text-to-SQL benchmark): read titles before trusting a count.
- Citation edges cover references that have an arXiv id; others are counted and skipped.
- The harvesters and probe engines talk to live APIs and are not tested offline; the graph,
  taxonomies, probe sets, catalog and CLI are.

## Data and terms of use

The code is MIT licensed. The data it fetches is not covered by that licence: arXiv metadata is
CC0, but abstracts and PDFs belong to their authors under the licence each paper chose; bioRxiv,
Crossref, OpenReview and Semantic Scholar have their own terms. Keep harvested data out of the
repository (`data/` is git-ignored) and check those terms before sharing any of it.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).
If you use Eidothea in research, please cite it ([CITATION.cff](CITATION.cff)).

## License

[MIT](LICENSE)
