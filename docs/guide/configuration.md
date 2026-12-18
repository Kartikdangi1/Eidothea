# Configuration

Everything is an environment variable, so nothing secret is written to a file. `eidothea doctor`
shows which are set. This page is generated from `eidothea.config.SETTINGS` (`tests` check it is current).

| setting | group | what it does | secret |
|---|---|---|---|
| `EIDOTHEA_DATA` | paths | data directory: paper store, caches, scans, full texts (default: `data`) |  |
| `EIDOTHEA_HTTP_CACHE` | paths | 0 turns off the response cache (stable lookups are reused for a day) (default: `1`) |  |
| `EIDOTHEA_CONTACT` | identity | email or URL in the User-Agent; Unpaywall and Crossref's polite pool need an email |  |
| `OPENALEX_API_KEY` | keys | OpenAlex: cursor paging past 10,000 results | yes |
| `S2_API_KEY` | keys | Semantic Scholar: steady 1 request/s, S2ORC full texts | yes |
| `SERPAPI_KEY` | keys | Google Scholar results through SerpAPI (discover --sources scholar) | yes |
| `IEEE_API_KEY` | keys | IEEE Xplore: search and abstracts of IEEE papers (discover --sources ieee, enrich) | yes |
| `SPRINGER_API_KEY` | keys | Springer Nature: search and abstracts (discover --sources springer, enrich) | yes |
| `CORE_API_KEY` | keys | CORE open-access full texts | yes |
| `GITHUB_TOKEN` | keys | GitHub search for authors' repositories (find-free); higher rate limit | yes |
| `OPENREVIEW_USERNAME` | keys | OpenReview login for fetch-openreview (optional) |  |
| `OPENREVIEW_PASSWORD` | keys | OpenReview login for fetch-openreview (optional) | yes |
| `OPENREVIEW_TOKEN` | keys | OpenReview token instead of a login (optional) | yes |
| `ZOTERO_API_KEY` | keys | Zotero: eidothea cite --zotero | yes |
| `ZOTERO_USER_ID` | keys | Zotero user library for eidothea cite --zotero |  |
| `ZOTERO_GROUP_ID` | keys | Zotero group library instead of the user library |  |
| `EIDOTHEA_LLM_URL` | summaries | OpenAI-compatible model server for summaries |  |
| `EIDOTHEA_LLM_MODEL` | summaries | model name on that server |  |
| `EIDOTHEA_LLM_KEY` | summaries | key for that server | yes |
| `EIDOTHEA_EMBED_MODEL` | semantic | sentence-embedding model for eidothea semantic (default: `BAAI/bge-small-en-v1.5`) |  |
| `EIDOTHEA_GROBID_URL` | full text | GROBID server for PDF parsing (better than the built-in parser) |  |
| `EIDOTHEA_S2ORC_DIR` | full text | directory of downloaded S2ORC shards |  |
| `EIDOTHEA_LOCAL_FULLTEXT` | full text | your own PDF/TeX folders, separated by the path separator |  |
