# Automation and MCP

## A daily digest on GitHub

`.github/workflows/watch.yml` reads the feeds on weekday mornings, runs an incremental discovery and
opens one issue per probe set listing the new papers by probe. It is off until you set the repository
variable `EIDOTHEA_WATCH_SETS` (for example `medical_robotics robot_learning`); optional secrets
`S2_API_KEY` and `OPENALEX_API_KEY` make it faster. The paper store is kept in the Actions cache.

Locally, the same in one line: `eidothea feeds watch --scan --tag medical_robotics --markdown digest.md`.

## Caching and incremental runs

Stable lookups (OpenAlex works by id, citing lists, OpenCitations, recommendations, Hugging Face
artifacts) are reused from `data/cache/http` for a day; `EIDOTHEA_HTTP_CACHE=0` turns that off.
`discover --incremental` and `build --incremental` search only the months since the last run.

## The MCP server

`pip install "eidothea[mcp]"` and `eidothea mcp` let any MCP-capable model drive the pipeline: `build`,
`discover`, `feeds_scan`, `watch`, `find_missed`, `similar_papers`, `trending`, `ask`, `get_paper` and
more. Long work runs as background jobs that the model polls with `job_status`.
