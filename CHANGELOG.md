# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added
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

### Changed
- `scan-arxiv-topics` takes `--set` and `--from/--to` (default: the last 24 months) instead of fixed windows.
- `analyze-robotics-sweep` is now `analyze-sweep`.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7`.
- `body-map`, `robot-map` and `actuator-map` take their corpora as arguments; date defaults are relative to today.

### Removed
- `scan-arxiv-neuro`, `scan-arxiv-papers`, `build-neuro-catalog`, `build-literature-catalog`,
  `download-arxiv-pdfs`, `download-cited-papers` and `build-papers-bibliography`, replaced by the commands above.

## [0.1.0]

- First version: harvesters, topic probes, taxonomies for robotics, neuroscience, humanoids and
  actuators, sweep analysis, maps, and the NetworkX graph layer.
