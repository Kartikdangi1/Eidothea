# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added
- A logo (a magnifying glass over the sea, with a citation network in the lens), drawn by
  `scripts/make_logo.py`, in light and dark versions; shown in the README and on the docs site.
- Semantic search (`eidothea semantic rank|find|similar|duplicates|index`): local sentence embeddings
  (`eidothea[semantic]`, default `BAAI/bge-small-en-v1.5`, cached in the store) or TF-IDF without
  dependencies. `find` lists papers that read like a field but matched none of its probes.
- More routes from known papers: `snowball --via opencitations` (the open OpenCitations index) and
  `eidothea recommend` (Semantic Scholar recommendations, falling back to one seed at a time when
  rate-limited).
- Sources: `ieee` and `springer` (free keys), `clinicaltrials` (ClinicalTrials.gov) and `datacite`
  (datasets and software), all opt-in.
- Feeds: Hacker News stories that link papers, Bluesky accounts (`feeds add-bluesky`), followed
  researchers (`feeds add-author`, through OpenAlex and arXiv). Attention signals (HN points, Hugging
  Face upvotes, Bluesky likes) in a new `signals` table; `eidothea trending` ranks recent papers by them.
- `eidothea enrich`: missing abstracts (Semantic Scholar, IEEE, Springer), Hugging Face models,
  datasets and Spaces per arXiv paper, GitHub stars. `build` now also runs `recommend` and abstract
  enrichment.
- `eidothea ask`: BM25 (and embedding) retrieval over full-text paragraphs, and with a model server an
  answer whose quotes are checked against the passages they cite.
- `eidothea cite`: BibTeX, RIS and CSL-JSON export, and `--zotero` to create items through the Zotero API.
- `feeds watch --markdown` digests with one watch mark per tag, and `.github/workflows/watch.yml`, a
  daily digest issue per probe set (off until `EIDOTHEA_WATCH_SETS` is set).
- `--incremental` for `discover` and `build`; a response cache in `http` for stable lookups.
- MCP tools `recommend`, `enrich`, `find_missed`, `similar_papers`, `trending`, `ask`.
- Release workflow (PyPI trusted publishing), documentation site (mkdocs with the API reference),
  mypy on the core modules and a broader ruff rule set in CI.
- `eidothea build <set>`: a whole field in one command. Discover, venue scans and feeds run at the
  same time, then snowballing and the ranked catalog; full texts and summaries on request. Prints a
  stage table and saves the report in `runs/`. Probe sets name their venues in `VENUES`.
- `eidothea doctor`: every setting (set or not, secrets never shown) and what it unlocks, the
  sources and what they need, the model tier, the store.
- Python API `eidothea.api`: one function per stage on one store (`discover`, `snowball`,
  `scan_venues`, `scan_feeds`, `watch`, `search`, `get_paper`, `fetch_fulltext`, `find_free`,
  `summarize`, `recall`, `build`, `doctor`), each returning a plain dict.
- MCP tools `build` and `doctor`; `eidothea --help` lists commands in sections.

### Changed
- One layer for each concern: `config` holds every environment setting; every network call goes
  through `http` (new `get_json`, `post_json`, `Response.json()`, `HttpError`, `Retry-After`), including
  the arXiv OAI and bioRxiv harvesters, `fetch-references` and `crossref-scan`; venues and feeds share
  `registry.Registry`; all taxonomies tag through `taxonomy.base.tagger`. `discover` and `snowball` are
  library functions with thin command wrappers.
- Early discovery: `eidothea feeds` reads arXiv's daily RSS (rss.arxiv.org, categories combined into two
  requests), Hugging Face daily papers, bioRxiv/medRxiv by date and category, journal early-access tables
  of contents (IEEE, Nature, Science, Elsevier) and new Crossref DOIs by ISSN; keeps the items that match a
  probe (`feed:<name>` sources). `feeds watch` lists papers new since the last watch, by probe; `feeds lead`
  measures how many recent feed papers OpenAlex does not have yet (74% for the last two days);
  `feeds sniff`, `add`, `add-journal` and `candidates` find new feeds. MCP tools `feeds_scan` and `watch`.
- More discover sources: OpenReview and Crossref posted content (bioRxiv, medRxiv, SSRN, Research Square)
  by default; HAL, DOAJ, Zenodo and OSF Preprints opt-in.
- Medical and surgical robotics: probe set and taxonomy `medical_robotics` (surgical robots and autonomy,
  surgical data science, interventional robots, rehabilitation and prosthetics, medical image computing),
  venues `miccai-2025`, `miccai-2024` (open-access pages), `tmrb-2025`, `ijcars-2025`, `media-2025`.
  Paper pages without `citation_*` tags (MICCAI's) are read from `og:title`, the author tag and the
  description.
- Legal free versions of paywalled papers: `find-free` and three new `fetch-fulltext` sources:
  `arxiv-title` (the preprint by exact title), `openalex-oa` (every open-access location, including those of
  same-title sibling records such as a journal paper's free conference version) and `github` (arXiv links
  and PDFs in the authors' repositories and project pages). A free PDF must show the paper's title before
  it is accepted. MCP tool `find_free`.
- Probes `affordance_learning_manipulation` and `neural_feature_fields_robotics` in `robot_learning`.
- `querylang.Matcher`: probe tagging about 40 times faster (0.4 ms a paper for all 235 probes).
- Faster discovery: probes of one source run in parallel, OpenAlex paced at about 7 requests a second,
  arXiv pages of 1,000, snowball seeds and OpenAlex id batches in parallel, venue pages a few at a time,
  several venues at once, SQLite `synchronous=NORMAL`. Building a robot-learning store with discovery,
  snowballing and two venue scans: about 10 min before, 2 min 11 s after.
- `scan-arxiv-topics` takes `--set` and `--from/--to` (default: the last 24 months) instead of fixed windows.
- `analyze-robotics-sweep` is now `analyze-sweep`.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7`.
- `body-map`, `robot-map` and `actuator-map` take their corpora as arguments; date defaults are relative to today.

### Fixed
- Snowballing no longer keeps papers that merely cite several famous seed papers (a remote-sensing
  paper citing U-Net and ViT is not medical robotics): unmatched papers must be cited by the seeds.
- `fetch-references` sent the Semantic Scholar key on curl's command line (visible in the process
  list); it now goes on stdin like every other request.
- The MCP `feeds_scan` tool could not start its job.
- The store accepts authors given as `{"name": ...}` or `{"given", "family"}` objects.
- arXiv access follows arXiv's rules: content from `export.arxiv.org` (not `arxiv.org`, whose robots.txt
  asks for a 15 s crawl-delay and disallows `/e-print`), LaTeX source from `/src`, the API on one
  connection at a time (`http.EXCLUSIVE`), pacing per host and path (`http.pace_key`).
- Probe matching treats hyphens and punctuation like spaces, as arXiv's search does
  (`sample-efficient` now finds "sample efficient").
- Finding papers:
  - A paper store (SQLite) that merges every version of a work from every source by id or fuzzy title,
    and records which source and probe found it (`store stats|search|show|export`).
  - `discover`: a probe set across arXiv, OpenAlex, Semantic Scholar and Europe PMC in parallel
    (Crossref, DBLP and Google Scholar via SerpAPI opt-in), with per-source run health and a progress file.
  - `eidothea.querylang`: probes written once in arXiv syntax, translated for every source and matched
    locally, so every paper gets the same probe tags whatever found it.
  - `snowball`: backward and forward citation snowballing through OpenAlex.
  - `venues`: whole proceedings (PMLR, RSS, CVF, NeurIPS, ACL, and any venue through OpenAlex), with
    `sniff`, `add`, `add-openalex`, `test` and `candidates`.
  - `eidothea.pagemeta`: paper metadata from any page's `citation_*`, Dublin Core and JSON-LD tags.
  - `ingest` (ids, DOIs, URLs) and `import-refs` (BibTeX, RIS, CSV: Google Scholar, Zotero, Publish or Perish).
  - `recall`: coverage against reference sets built from survey reference lists.
- `eidothea mcp`: an MCP server with 21 tools, background jobs and compact results, for any model.
- Full text and summaries without an agent:
  - `fetch-fulltext` gets each paper's full text from local bulk downloads, S2ORC, arXiv HTML, arXiv
    LaTeX source (pandoc), PubMed Central, CORE, Unpaywall and Semantic Scholar open-access PDFs,
    in parallel with one pace per host, cached and resumable.
  - Parsers for arXiv's LaTeXML HTML, JATS (PMC, bioRxiv MECA), TEI (GROBID), S2ORC records and PDF
    text (GROBID, Docling or PyMuPDF).
  - `summarize` writes an extractive evidence card for every paper and, with a local OpenAI-compatible
    model (vLLM, Ollama), a summary in which every claim carries a verbatim quote; a verifier checks
    every quote and number against the full text.
  - `fetch-s2orc` downloads the S2ORC dataset; `build-catalog --summaries` adds summary status.
- `eidothea.http`: polite HTTP with one pace per host, thread-safe, API keys kept off the command line.
- `fetch-citations` sends `S2_API_KEY` when set.
- Probe sets, one module per field in `eidothea.probes.sets`: `robot_learning`, `humanoid`,
  `ml_transfer` and `neuro`, each with its queries, groups, scoring themes and trends.
- `scan-arxiv-recent`: every new paper per probe, updated incrementally.
- `build-catalog`: one catalog builder for any probe scan.
- `download-pdfs` (from a scan, a bibliography manifest or a list of ids), `build-bibliography`, `tex-to-unicode`.
- More fields: probe sets `legged_running`, `climbing`, `physics`, `virtual_patient` and `uq_whitebox`,
  and taxonomies `legged_running`, `physics`, `virtual_patient` and `uq_whitebox`.
- `harvest-arxiv-queries`: a relevance-capped corpus from a probe set's queries, with seed ids.
- `scan-to-sweep`: a probe scan as a tagged sweep (catalog, abstracts, summary) for the graph.
- `graph.group_bridges`: papers that carry a topic from each of two taxonomy groups.
- `build-catalog --citations` ranks each probe's papers by citation count.
- `--only` accepts group prefixes (`--only sim_`) in every probe command.
- Landscape: uncertainty quantification and black-box-to-white-box methods (`docs/landscapes/`).
- `eidothea.arxiv`: one rate-limited arXiv client shared by every command; `EIDOTHEA_CONTACT` sets a
  contact in the User-Agent.
- Contributing guide, code of conduct, security policy, citation file, issue and PR templates.

### Removed
- `scan-arxiv-neuro`, `scan-arxiv-papers`, `build-neuro-catalog`, `build-literature-catalog`,
  `download-arxiv-pdfs`, `download-cited-papers` and `build-papers-bibliography`, replaced by the commands above.

## [0.1.0]

- First version: harvesters, topic probes, taxonomies for robotics, neuroscience, humanoids and
  actuators, sweep analysis, maps, and the NetworkX graph layer.
