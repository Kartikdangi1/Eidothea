# Security policy

## Supported versions

Only the latest release on the `main` branch receives fixes.

## Reporting a vulnerability

Please do **not** open a public issue. Report it privately through
[GitHub private vulnerability reporting](https://github.com/Kartikdangi1/eidothea/security/advisories/new),
with the steps to reproduce and the impact you expect. You should get an answer within a week.

## Scope

Eidothea runs locally and calls public APIs (arXiv, bioRxiv, Crossref, OpenReview, Semantic Scholar).
Relevant issues include command or path injection through arguments or API responses, unsafe parsing
of downloaded data, and credentials (`OPENREVIEW_*`, `S2_API_KEY`) leaking into logs, files or
requests to the wrong host. Credentials are read from the environment only; never pass them as
arguments or commit them.
