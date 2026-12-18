<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo.svg" alt="Eidothea logo: a magnifying glass over the sea, with a citation network in the lens" width="140">
</picture>

# Eidothea

**A literature research toolkit.**<br>
Find a field's papers across 20+ sources and early-discovery feeds into one deduplicated store,
measure coverage, rank by meaning, and answer questions with quote-checked summaries.<br>
Command line, Python API and MCP server.

[![CI](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml/badge.svg)](https://github.com/Kartikdangi1/eidothea/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[Quick start](#quick-start) · [Fields](#fields) · [Workflows](#workflows) · [Find every paper](#find-every-paper) · [Full text & summaries](#full-text-and-summaries) · [MCP server](#mcp-server) · [The graph](#the-graph) · [Commands](#commands) · [Add a field](#add-a-field)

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

A whole field in one command, into the paper store:

```bash
eidothea doctor                      # what is set up: keys, sources, model tier, store
eidothea build medical_robotics      # discover + venues + feeds at once, then snowball and a ranked catalog
eidothea build robot_learning --from 2024-01 --fulltext 100 --summarize
```

`build` prints a table of what each stage added and how long it took, and saves the report under
`data/runs/`. A live `eidothea build medical_robotics --from 2025-06 --per-query 50 --seeds 10` built a
store of 4,654 papers in about two minutes.

The same steps from Python, one function per stage, each returning a plain dict:

```python
from eidothea import api as eid

store = eid.open_store()
eid.discover(store, "medical_robotics", start="2025-01")
eid.scan_venues(store, ["miccai-2025"])
eid.scan_feeds(store)
eid.snowball(store, "medical_robotics")
for p in eid.search(store, tag="medical_robotics/surgical_robot_learning", limit=10):
    print(p["year"], p["title"])
```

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
| **Medical & surgical robotics** | `medical_robotics`: surgical robots and their autonomy, surgical data science, catheter, continuum and magnetic robots, needles, robotic ultrasound, rehabilitation and prosthetics, medical image computing (the MICCAI field) | `medical_robotics` |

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

## Find every paper

Keyword search on one index misses a lot. Eidothea finds papers six ways and merges them into **one
paper store** (`$EIDOTHEA_DATA/papers.db`, SQLite), where the arXiv preprint, the conference version
and the OpenReview submission of a work become one paper, matched by arXiv id, DOI, OpenAlex id or
fuzzy title, with every source that found it recorded.

```bash
eidothea discover --set robot_learning --from 2023-01      # arXiv, OpenAlex, Semantic Scholar, Europe PMC at once
eidothea snowball --set robot_learning                      # references and citations of the set's top 50 papers
eidothea venues scan corl-2024 rss-2024 icra-2025           # every paper of whole proceedings
eidothea feeds watch --scan                                 # today's papers, before the search indexes have them
eidothea ingest 2507.07969 https://proceedings.mlr.press/v270/grannen25a.html
eidothea import-refs scholar.bib --source scholar           # Google Scholar / Zotero / Publish or Perish exports
eidothea store search "action chunking" --tag robot_learning
```

| Way | What it adds |
|---|---|
| `discover` | runs a probe set on every source in parallel: arXiv, OpenAlex, Semantic Scholar, Europe PMC, OpenReview (submissions, including ones under review) and bioRxiv/medRxiv/SSRN/Research Square preprints by default. Probes are written once in arXiv syntax and translated for each. Crossref, HAL, DOAJ, Zenodo, OSF Preprints, DBLP and Google Scholar (via [SerpAPI](https://serpapi.com)) are opt-in (`--sources`). Each run reports per-source health: fetched, kept, added, errors, OK/WARN/FAIL. |
| `snowball` | follows the citation graph of the field's most cited papers through OpenAlex (and the open OpenCitations index with `--via opencitations`), backward (what they cite) and forward (what cites them). This finds papers that use different words. A paper that matches no probe is kept only when several seeds cite it. |
| `recommend` | Semantic Scholar's recommendations for the field's best papers: work that neither cites nor is cited by them. |
| `semantic` | ranks by meaning (local embeddings with `eidothea[semantic]`, TF-IDF without): `semantic find --set X` lists papers in the store that read like the field but matched no probe; `similar`, `rank` and `duplicates` too. |
| `venues` | reads whole proceedings: PMLR (CoRL, ICML), RSS, CVF, NeurIPS, ACL, MICCAI (2024, 2025 open access), and any journal or conference through OpenAlex (ICRA, IROS, RA-L, T-MRB, IJCARS, Medical Image Analysis, ...). `venues sniff URL` works out how to read a new site; `venues candidates` lists the venues your papers come from that are not registered yet. |
| `feeds` | reads the places that publish a paper first: arXiv's daily RSS, Hugging Face daily papers, bioRxiv and medRxiv by date, and journals' early-access tables of contents (RA-L, T-RO, T-MRB, TMI, Medical Image Analysis, Science Robotics, Nature MI, Nature BME). Items that match a probe are stored; `feeds watch` lists what is new since the last watch, by probe. Of the feed papers from the last two days, 74% were not in OpenAlex yet (`feeds lead`). `feeds add-journal NAME` finds a journal's feed from its OpenAlex record; `feeds candidates` suggests feeds for the journals your papers come from. Hacker News stories that link papers, Bluesky accounts (`feeds add-bluesky`) and researchers you follow (`feeds add-author "Name"`) are feeds too; their points, likes and upvotes feed `eidothea trending`. |
| `enrich` | fills missing abstracts (Semantic Scholar; IEEE Xplore and Springer Nature with their free keys), and records Hugging Face models and datasets and GitHub stars per paper. |
| `ingest` | any arXiv id, DOI or paper URL, read from the `citation_*` tags publishers add for Google Scholar. |
| `import-refs` | BibTeX, RIS or CSV, including Google Scholar exports. Scholar itself is not scraped: its terms and robots.txt forbid it. |

Every paper is tagged with every probe of every built-in set it matches (title + abstract), whichever
source found it. `eidothea store export --tag <set>` hands the store's papers to `build-catalog`,
`fetch-fulltext --store` and the rest of the pipeline.

### Measure coverage

```bash
eidothea recall build robot_learning --survey 10.1109/tro.2025.3631816 10.1007/s11263-026-02893-1
eidothea recall eval robot_learning --set robot_learning --since 2023
```

`recall build` turns the reference lists of survey papers into a reference set; `recall eval` reports
the share of it the store holds, by venue kind, year and survey, which sources found the hits (and which
hits *only* one source found), and the misses. Measured on robot learning with the two surveys above
(185 reference papers from 2023 on, December 2026):

| Store built with | Recall |
|---|---:|
| two probes on all sources, then 10-seed snowball | 17.8 % |
| + all 12 `robot_learning` probes on arXiv, Semantic Scholar, Europe PMC, Crossref | 30.3 % |
| + OpenAlex | 36.2 % |
| + snowball from the 50 most cited papers | 61.1 % |
| fresh store: 14 probes (with affordances and neural feature fields), snowball, CoRL + RSS venue scans | **64.9 %** |

Snowballing alone found 57 reference papers no other source had. The misses pointed at topics no probe
covered (affordances, neural feature fields); probes for both now catch 10 of the 72 papers missed before.

**Speed.** The fresh store in the last row took 2 min 11 s to build: discovery on five sources 47 s,
a 50-seed snowball 18 s, both venue scans (398 papers) 66 s. The same work took about 10 minutes before
probe tagging was rewritten (0.4 ms a paper instead of 18 ms) and sources started running their probes
in parallel, each host still at its own pace.

## MCP server

`eidothea mcp` serves the whole pipeline to any MCP-capable model (Claude, or any other client):

```bash
pip install -e ".[mcp]"
claude mcp add eidothea -- eidothea mcp          # Claude Code; other clients: command "eidothea", args ["mcp"]
```

Its 32 tools follow one pattern: compact results by default, depth on request, long work in the
background. `overview` shows what is on; `discover`, `snowball`, `scan_venues`, `fetch_fulltext`,
`summarize` and `recall_build` start background jobs polled with `job_status` (per-source health, log
tail); `search_papers` lists papers without text; `get_paper(id, view=...)` returns the record, the
evidence card, the verified summary, one section or the capped full text; `recall_eval` measures
coverage. Both tiers work: evidence cards with no model, verified summaries with
`EIDOTHEA_LLM_URL`/`EIDOTHEA_LLM_MODEL` set. Background jobs run as subprocesses, so they always use the
code on disk; `check_server_freshness` says when in-process tools need a restart.

### Daily digest and automation

`.github/workflows/watch.yml` reads the feeds each weekday morning, runs an incremental discovery and
opens one GitHub issue per probe set with the new papers, grouped by probe. Set the repository
variable `EIDOTHEA_WATCH_SETS` (for example `medical_robotics robot_learning`) to turn it on. Locally:
`eidothea feeds watch --scan --tag medical_robotics --markdown digest.md`. Stable lookups are cached
for a day (`data/cache/http`) and `--incremental` searches only the months since the last run.
Documentation site: `mkdocs serve` (published by `.github/workflows/docs.yml`).

## Full text and summaries

Abstracts are not enough to decide on. Eidothea fetches each paper's **full text** and summarises it
**without an agent**: a fixed pipeline where every claim is checked against the paper.

```bash
eidothea fetch-fulltext --scan data/scans/neuro        # or --catalog catalog.tsv.gz, --ids ...
eidothea summarize                                     # evidence cards: no model, thousands per minute
EIDOTHEA_LLM_URL=http://localhost:8000/v1 EIDOTHEA_LLM_MODEL=<model> eidothea summarize --workers 32
eidothea build-catalog data/scans/neuro --summaries data/summaries
```

**Full text, best source first.** Local bulk downloads (`--local`), the S2ORC dataset (`--s2orc`),
arXiv's HTML version (built from the authors' LaTeX, so no OCR is needed), arXiv LaTeX source
(through `pandoc`), PubMed Central XML, CORE, and open-access PDFs found by Unpaywall and Semantic
Scholar. Papers are fetched in parallel while every host is paced on its own, results are cached, and
reruns only fetch new papers. `eidothea fetch-fulltext --list-sources` shows what each source needs.

**Free versions of paywalled papers.** Most journal and conference papers have a version their authors or
publishers made free. `fetch-fulltext` looks for it before giving up, and `eidothea find-free DOI ...` lists
what it finds without downloading. The routes:
- the arXiv preprint, found by exact title;
- every open-access location OpenAlex lists, including those of the paper's other OpenAlex records (a
  journal paper's free conference version, for example);
- Semantic Scholar's and Unpaywall's open-access links, often the authors' or labs' own pages;
- the authors' GitHub repositories and project pages.

A PDF is accepted only if it shows the paper's title. Shadow libraries and request forums are not used.

**Summaries you can check.**

- The **evidence card** quotes the paper's own sentences (contributions, method, results with
  numbers, limitations, captions) with their sections. No model, so nothing can be invented.
- The **model summary** sends the whole paper to a local model once, with fixed questions; every
  answer must quote the paper. Any OpenAI-compatible server works: [vLLM](https://github.com/vllm-project/vllm)
  on a GPU batches many papers at once, [Ollama](https://ollama.com) runs on a laptop.
- The **verifier** then matches every quote against the full text and checks every number in a claim.
  Each paper is marked `verified`, `partly verified` or `unverified`, and each failed claim says why.

<details>
<summary><b>Speed and what to install</b></summary>

| Step | 2,000 papers | Notes |
|---|---|---|
| Fetch from arXiv | about 1 h, once | from `export.arxiv.org` at arXiv's harvesting rate (about 2 a second); other hosts in parallel |
| Fetch from local bulk data or S2ORC | minutes | no per-paper requests |
| Evidence cards | under a minute | pure Python |
| Model summaries, one server GPU (vLLM, 7–8B model) | roughly 30–60 min | many papers per batch (`--workers`) |
| Model summaries, laptop (Ollama) | roughly a day | one paper at a time |
| Verification | seconds | text matching |

The model timings are estimates for papers of about 10,000 words; measure on your own hardware.

Optional: `pandoc` (LaTeX source), and a PDF converter for papers without HTML or XML:
a [GROBID](https://github.com/kermitt2/grobid) server (`EIDOTHEA_GROBID_URL`),
[Docling](https://github.com/docling-project/docling), or PyMuPDF (`pip install "eidothea[pdf]"`).
Keys that unlock more sources: `S2_API_KEY` (S2ORC and faster citations), `CORE_API_KEY`, and an
email in `EIDOTHEA_CONTACT` (Unpaywall).

</details>

> [!NOTE]
> Verification catches invented quotes and numbers, not a claim that misreads a passage it quotes
> correctly. A verified summary tells you which papers to read and where; for decisions that matter,
> read them.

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
| Start here | `build` | a whole field in one go: discover, snowball, venues, feeds, ranked catalog |
| | `doctor` | what is configured: every setting and what it unlocks, sources, model tier, store |
| Find | `discover` | a probe set across arXiv, OpenAlex, Semantic Scholar, Europe PMC, ... at once |
| | `recommend` | papers like the field's best ones (Semantic Scholar recommendations) |
| | `semantic` | rank by meaning; papers the probes missed; similar papers; duplicates |
| | `enrich`, `trending` | missing abstracts, models, datasets, stars; recent papers by attention |
| | `snowball` | papers the field's top papers cite, and papers citing them |
| | `venues` | scan whole proceedings; sniff, add and suggest venues |
| | `feeds` | early discovery: arXiv daily, HF papers, bio/medRxiv, journal early access; `watch`, `lead` |
| | `ingest`, `import-refs` | papers by id or URL; BibTeX/RIS/CSV (Google Scholar, Zotero) |
| | `store` | the paper store: stats, search, show, export |
| | `recall` | coverage against survey reference lists |
| Harvest | `harvest-arxiv-oai` | bulk arXiv metadata for a category set (OAI-PMH) |
| | `harvest-biorxiv` | bioRxiv metadata for a subject and date range |
| | `harvest-arxiv-queries` | a corpus from a probe set's queries (relevance-capped) |
| | `fetch-openreview` | public OpenReview submissions of a venue |
| | `crossref-scan` | journal articles from Crossref |
| | `fetch-citations` | citation counts (Semantic Scholar) |
| | `fetch-references` | citation edges: who cites whom (Semantic Scholar) |
| | `fetch-fulltext` | full text of each paper: local files, S2ORC, arXiv, PMC, open-access PDFs |
| | `fetch-s2orc` | download the S2ORC full-text dataset (needs `S2_API_KEY`) |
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
| Summarise | `summarize` | evidence card + verified model summary of each full text |
| | `ask` | the passages that answer a question, and a quote-checked answer with a model server |
| | `cite` | BibTeX, RIS or CSL-JSON of a set's papers, or straight into Zotero |
| Serve | `mcp` | MCP server for any model (`pip install "eidothea[mcp]"`) |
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
| `eidothea.taxonomy` | field taxonomies as `(id, group, label, regex)` rows; `taxonomy.base` tags with them |
| `eidothea.analysis` | tag, count and rank a harvest; body, robot and actuator maps; trends |
| `eidothea.graph` | the linked graph and its analytics |
| `eidothea.store`, `eidothea.querylang` | the paper store; one query language for every source |
| `eidothea.discover` | discovery sources, feeds and watch, snowballing, venues, ingest and imports |
| `eidothea.recall`, `eidothea.mcp_server` | coverage measurement; the MCP server |
| `eidothea.fulltext` | full-text sources and parsers (arXiv HTML, JATS, TEI, S2ORC, LaTeX, PDF) |
| `eidothea.summarize` | evidence cards, model summaries and their verification |
| `eidothea.report` | catalogs, Markdown tables, BibTeX |
| `eidothea.api`, `eidothea.pipeline` | the Python API (one function per stage); `build` and `doctor` |
| `eidothea.semantic`, `eidothea.ask`, `eidothea.bib` | ranking by meaning; questions over full texts; citation export and Zotero |
| `eidothea.config` | every environment setting in one place (`eidothea doctor` lists them) |
| `eidothea.registry` | named registries with a user overlay (venues, feeds) |
| `eidothea.arxiv`, `eidothea.http` | the arXiv client, and polite HTTP with one pace per host (every network call) |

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

- **Polite by design.** Every host has its own pace (`eidothea/http.py`), and every run resumes where
  it stopped. arXiv is used the way its [harvesting](https://info.arxiv.org/help/bulk_data.html) and
  [API](https://info.arxiv.org/help/api/tou.html) rules ask: content from `export.arxiv.org` at about two
  requests a second, the API one request every 3 s on a single connection, and nothing from `arxiv.org`
  itself (its robots.txt asks for a 15 s crawl-delay). If arXiv answers 406 or 429 repeatedly, stop and
  retry later.
- **Citation edges** cover references that have an arXiv id; the rest are counted and skipped.
- **Tests** run offline and cover the graph, taxonomies, probe sets, catalog, full-text parsers,
  summaries (against a fake model server) and CLI. Harvesters and fetchers talk to live APIs.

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
