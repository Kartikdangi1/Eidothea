<div align="center">

# Eidothea

**Reproducible literature landscapes.**<br>
Harvest paper metadata, follow focused questions, tag every paper with a field taxonomy,
rank what to read, and link it all into one graph of papers, topics and citations.

[![CI](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml/badge.svg)](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[Quick start](#quick-start) · [Fields](#fields) · [Workflows](#workflows) · [The graph](#the-graph) · [Commands](#commands) · [Add a field](#add-a-field)

</div>

---

In the *Odyssey*, the sea nymph Eidothea shows Menelaus how to pin down Proteus, the old man of the
sea who keeps changing shape. This toolkit does the same for a research field: it turns a shifting
stream of preprints into counts, reading lists and a citation graph that anyone can rebuild with the
same commands.

```mermaid
flowchart LR
    A["Harvest<br/>arXiv, bioRxiv,<br/>OpenReview, Crossref"] --> C["Tag and rank<br/>field taxonomies"]
    B["Probe<br/>focused arXiv queries"] --> C
    C --> D["Link<br/>citations, topics, authors"]
    D --> E["Report<br/>catalogs, tables,<br/>BibTeX, GraphML"]
```

## Quick start

Python 3.10+ and `curl` on the path.

```bash
git clone https://github.com/Kartikdangi1/eidothea && cd eidothea
pip install -e .
export EIDOTHEA_CONTACT="you@example.org"   # optional: a contact in the User-Agent, as arXiv asks

eidothea scan-arxiv-topics --set neuro --only eff_ --out data/scans/neuro   # ~20 s per probe
eidothea build-catalog data/scans/neuro
```

`data/scans/neuro/tables.md` now shows how fast each topic grew over the last two years, with the
papers to read first; `catalog.tsv` ranks every paper found. Everything lands under `./data`
(or `$EIDOTHEA_DATA`), which is git-ignored.

## Fields

Ready-made definitions you can use as they are or copy for your own field. A **taxonomy** maps a
whole field (every paper of a harvest gets subfield tags); a **probe set** follows focused questions
with named arXiv queries.

| Field | Probe set | Taxonomy |
|---|---|---|
| **Robot learning** | `robot_learning`: generative policies, action chunking, RL from demonstrations and interventions | `robotics`: every subfield of cs.RO |
| **Humanoids** | `humanoid`: whole-body control, loco-manipulation, teleoperation, real-world RL | `humanoid` (by the parts a team builds), `actuator` (joint drives) |
| **Legged running** | `legged_running`: sim-to-real, tendon and elastic legs, speed, RL recipe, reward design | `legged_running` |
| **Climbing robots** | `climbing`: many-legged crawlers, wall climbers, steep terrain, minimal actuation | |
| **ML → robotics** | `ml_transfer`: language-model and general-ML techniques that could transfer to robot policies | |
| **Neuroscience** | `neuro`: brain findings on efficiency, creativity and reasoning | `neuro`: the whole field, ion channels to clinical imaging |
| **Uncertainty & white-box ML** | `uq_whitebox`: uncertainty quantification, interpretable and verified replacements, and the bridges | `uq_whitebox` |
| **Differentiable physics** | `physics`: interferometer simulation, sparse solvers, adjoints, JAX, and the same math elsewhere | `physics` |
| **Virtual patients** | `virtual_patient`: the research behind an AI simulated patient for medical education | `virtual_patient` |

## Workflows

### Map a whole field

Harvest every paper of a category, then tag, count and rank it with a taxonomy.

```bash
eidothea harvest-arxiv-oai --set cs:cs:RO --from 2024-10-01 --out data/harvest/cs_RO
eidothea analyze-sweep data/harvest/cs_RO/records.jsonl.gz --since 2024-10-01 --out data/sweeps/robotics
eidothea build-landscape-tables data/sweeps/robotics > data/robotics_tables.md
```

- **Neuroscience:** harvest `q-bio:q-bio:NC` (and bioRxiv with `harvest-biorxiv`), then
  `analyze-sweep --taxonomy neuro --primary q-bio.NC`.
- **Finer cuts:** `--taxonomy humanoid` or `actuator` re-tags a robotics harvest without harvesting again.
- **Reading lists:** `body-map`, `robot-map` and `actuator-map` turn sweeps into ranked lists per subsystem.

### Follow focused questions

Run a probe set against the arXiv search API.

```bash
eidothea scan-arxiv-topics --set neuro --out data/scans/neuro                  # counts per half-year + top papers
eidothea scan-arxiv-recent --set robot_learning --out data/scans/robot_learning   # every new paper; rerun to update
eidothea scan-arxiv-topics --set legged_running --only sim_ rw_ --out data/scans/legged   # just two groups

eidothea build-catalog data/scans/neuro              # catalog.tsv, tables.md, papers.jsonl.gz
eidothea trend-counts  data/scans/robot_learning     # which trends grew, first six months vs last six
```

- **To graph a scan,** turn it into a sweep: `eidothea scan-to-sweep data/scans/physics --taxonomy physics --out data/sweeps/physics`.
- **For a bigger corpus per question** (thousands of papers, relevance-capped):
  `eidothea harvest-arxiv-queries --set uq_whitebox --out data/harvest/uq`, then `analyze-sweep`.

## The graph

```bash
eidothea fetch-citations  data/sweeps/robotics/catalog.tsv.gz --out data/cites
eidothea fetch-references data/sweeps/robotics/catalog.tsv.gz --out data/refs
eidothea graph build data/sweeps/robotics/catalog.tsv.gz \
    --citations data/cites/citations.tsv --references data/refs/references.tsv \
    --abstracts data/sweeps/robotics/abstracts.jsonl.gz --also-tag neuro \
    --out data/graph.json.gz
eidothea graph report data/graph.json.gz --out data/GRAPH.md
eidothea graph export data/graph.json.gz --view topics --out data/topics.graphml   # open in Gephi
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
graph.group_bridges(g, "A uncertainty", "B white box")   # papers carrying a topic from each group
graph.topic_flow(g)             # which topic cites which
graph.coupling_graph(g)         # papers linked by shared references
```

A robotics sweep of 35,192 papers tagged with two taxonomies builds in about 90 s (almost all of it
regex-tagging abstracts) and reports in 2 s.

## Landscapes

Write-ups built with Eidothea, each with the commands that reproduce it:

- **[Uncertainty quantification and black-box-to-white-box methods](docs/landscapes/UNCERTAINTY_AND_WHITE_BOX.md)**
  (11,671 papers, `uq_whitebox` taxonomy, December 2026)

## Commands

Every command has `--help`. Run `eidothea` alone for the list.

<details>
<summary><b>All commands</b></summary>

| Stage | Command | What it does |
|---|---|---|
| Harvest | `harvest-arxiv-oai` | bulk arXiv metadata for a category set (OAI-PMH) |
| | `harvest-biorxiv` | bioRxiv metadata for a subject and date range |
| | `harvest-arxiv-queries` | a corpus from a probe set's queries (relevance-capped) |
| | `fetch-openreview` | public OpenReview submissions of a venue |
| | `crossref-scan` | journal articles from Crossref |
| | `fetch-citations` | citation counts (Semantic Scholar) |
| | `fetch-references` | citation edges: who cites whom (Semantic Scholar) |
| Probe | `scan-arxiv-topics` | a probe set: counts per window + most relevant papers |
| | `scan-arxiv-recent` | a probe set: every new paper, updated incrementally |
| | `scan-arxiv-monthly` | one query, month by month, full records |
| Analyse | `analyze-sweep` | tag, count and rank a harvest with a taxonomy |
| | `scan-to-sweep` | a probe scan as a tagged sweep, ready for the graph |
| | `trend-counts` | share of a scan's papers per trend, first vs last months |
| | `body-map` | papers by body system, beside their robot counterpart |
| | `robot-map` | papers by robot subsystem |
| | `actuator-map` | papers by actuator technology |
| Link | `graph` | build / report / export the linked literature graph |
| Publish | `build-catalog` | ranked catalog and growth tables from a scan |
| | `build-landscape-tables` | Markdown tables for a landscape document |
| | `build-bibliography` | BibTeX + manifest for a list of arXiv ids |
| | `tex-to-unicode` | TeX in Markdown to plain Unicode, for viewers without math |
| | `download-pdfs` | PDFs for your own reading (never redistributed) |

</details>

<details>
<summary><b>Package layout</b></summary>

| Package | What it does |
|---|---|
| `eidothea.sources` | arXiv OAI, bioRxiv, OpenReview, Crossref, Semantic Scholar, PDF download |
| `eidothea.probes` | the probe engines; `probes.sets` holds one module of named queries per field |
| `eidothea.taxonomy` | field taxonomies as `(id, group, label, regex)` rows |
| `eidothea.analysis` | tag, count and rank a harvest; body, robot and actuator maps; trends |
| `eidothea.graph` | the linked graph and its analytics |
| `eidothea.report` | catalogs, Markdown tables, BibTeX |
| `eidothea.arxiv` | the shared, rate-limited arXiv client |

</details>

## Add a field

- **Taxonomy:** a module with `SUBFIELDS = [(id, group, label, regex), ...]` plus `tag` and
  `tag_title`. Copy [`taxonomy/robotics_taxonomy.py`](src/eidothea/taxonomy/robotics_taxonomy.py);
  patterns are lowercase ASCII.
- **Probe set:** a module with `PROBES = {name: arXiv query}`, and optionally `GROUPS`, `THEMES`
  (catalog scoring) and `TRENDS`. See [`probes/sets/__init__.py`](src/eidothea/probes/sets/__init__.py).

Built-in fields live in `src/eidothea/taxonomy/` and `src/eidothea/probes/sets/`; anything importable
also works as a dotted path (`--set mypkg.my_probes`). Contributions of new fields are welcome.

## Good to know

> [!IMPORTANT]
> **Counts and scores are triage, not findings.** Keyword queries and relevance ranking both miss
> papers, and some words are ambiguous ("spider" is also a text-to-SQL benchmark). Read titles before
> trusting a count, and say which papers you read in full before calling anything a result.

- **Polite by design.** At least 3 s between arXiv requests, no parallel requests to one host, and
  every run resumes where it stopped. If arXiv answers 406 or 429 repeatedly, stop and retry later.
- **Citation edges** cover references that have an arXiv id; the rest are counted and skipped.
- **Tests** run offline and cover the graph, taxonomies, probe sets, catalog and CLI. Harvesters
  and probe engines talk to live APIs.

### Data and terms of use

The code is MIT licensed; the data it fetches is not. arXiv metadata is CC0, but abstracts and PDFs
belong to their authors under the licence each paper chose, and bioRxiv, Crossref, OpenReview and
Semantic Scholar have their own terms. Keep harvested data out of the repository (`data/` is
git-ignored), fetch PDFs only for your own reading, and check those terms before sharing any of it.

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately as described in
[SECURITY.md](SECURITY.md).

## Citing

If Eidothea helps your research, please cite it. GitHub's **Cite this repository** button reads
[CITATION.cff](CITATION.cff), or use:

```bibtex
@software{dangi_eidothea,
  author  = {Dangi, Kartik},
  title   = {Eidothea: reproducible literature landscapes},
  url     = {https://github.com/Kartikdangi1/eidothea},
  version = {0.1.0},
  license = {MIT}
}
```

## License

[MIT](LICENSE) © Kartik Dangi
