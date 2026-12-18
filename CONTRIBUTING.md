# Contributing to Eidothea

Thanks for helping. Bug reports, new taxonomies and probe sets, and fixes are all welcome.

## Set up

```bash
git clone https://github.com/Kartikdangi1/eidothea
cd eidothea
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
ruff check src tests --select E9,F
```

The tests run offline. Commands that harvest or probe talk to live APIs. When you try them,
point `--out` at `data/` (git-ignored), keep runs small (`--only`, `--top`, `--days`), and set
`EIDOTHEA_CONTACT` so API operators can reach you.

## How the code fits together

```
cli.py ──> pipeline.py (build, doctor) ──> api.py (one function per stage) ──> discover/, fulltext/, summarize/, recall.py
mcp_server.py ─────────────────────────────┘
every network call ──> http.py (pacing, retries, Retry-After)     every setting ──> config.py
venues and feeds ──> registry.py (built-in JSON + $EIDOTHEA_DATA overlay)
probe sets ──> probes/sets/<field>.py     taxonomies ──> taxonomy/<field>_taxonomy.py + taxonomy/base.py
```

- A new capability is a library function first (returning a plain dict), then a command in
  `cli.GROUPS`, then, if a model should drive it, an MCP tool. `api.py` re-exports it for Python users.
- Read settings with `config.get` / `config.has` and add new ones to `config.SETTINGS`, so
  `eidothea doctor` explains them. Never read `os.environ` elsewhere.
- Call the network through `http.get`, `http.get_json` or `http.post_json`, never `urllib` or a
  `curl` of your own.

## What makes a good change

- **A new field.** Add a taxonomy (`src/eidothea/taxonomy/<field>_taxonomy.py`, listed in
  `taxonomy.BUILTIN`, ending in `tag, tag_title = tagger(SUBFIELDS)`) or a probe set
  (`src/eidothea/probes/sets/<field>.py`, listed in `sets.BUILTIN`, with `VENUES` for `eidothea build`). Say in the module docstring what the field covers and what it deliberately leaves out.
- **Regexes stay lowercase ASCII.** The tagger lowercases text instead of using `re.I`;
  `tests/test_taxonomy.py` checks it.
- **Stay polite to the APIs.** All requests go through `eidothea/http.py`, which paces each host (and
  arXiv's API path) by the host's own rules; add a host there with its documented limit, never bypass
  it. Keep runs resumable. Changes that send more requests need a reason in the PR.
- **Never commit data or PDFs.** Harvests, catalogs and papers belong in `data/`.
- **Tests for logic.** Anything that does not need the network should have an offline test.

## Pull requests

1. Open an issue first for larger changes, so we can agree on the approach.
2. Keep a PR to one topic; update `CHANGELOG.md` under *Unreleased*.
3. Make sure `pytest -q`, `ruff check src tests` and `mypy` pass (CI runs all three).

By contributing you agree that your contribution is licensed under the MIT licence of this
repository, and that you will follow the [Code of Conduct](CODE_OF_CONDUCT.md).
