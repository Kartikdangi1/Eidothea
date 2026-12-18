# Getting started

Python 3.10+ and `curl` on the path.

```bash
git clone https://github.com/Kartikdangi1/eidothea && cd eidothea
pip install -e .                      # add [semantic] for embeddings, [mcp] for the MCP server
export EIDOTHEA_CONTACT="you@example.org"
eidothea doctor
```

`doctor` lists every setting (set or not; secret values are never shown), which sources are on and
what the others need, whether summaries and the MCP server are available, and the store.

## A whole field in one command

```bash
eidothea build medical_robotics
```

`build` searches every default source with the field's probe set, scans its venues and reads the
early-discovery feeds at the same time, then follows citations, asks for recommendations, fills in
missing abstracts and writes a ranked catalog (`data/scans/<set>_store/tables.md`). It prints a table
of what each stage added and saves the report under `data/runs/`.

| flag | effect |
|---|---|
| `--from 2024-01` | first month to search (default: 24 months ago) |
| `--incremental` | only the months since the field's last run: far fewer records to merge, though about as many requests |
| `--fulltext 100` | also fetch the full texts of the 100 most cited papers |
| `--summarize` | evidence cards, and model summaries with a model server |
| `--skip feeds snowball` | leave stages out |

## Fields

Probe sets live in `src/eidothea/probes/sets/` (robot learning, humanoids, legged running, climbing,
ML-to-robotics transfer, neuroscience, uncertainty and white-box ML, differentiable physics, virtual
patients, medical and surgical robotics). A set is a table of named queries in arXiv syntax, plus the
venues `build` scans for it. Adding a field is adding one such module.
