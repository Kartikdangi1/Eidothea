"""Fetch citation counts from the Semantic Scholar batch API for papers in a sweep catalog.

    eidothea fetch-citations data/sweeps/robotics/catalog.tsv.gz --out data/cites --primary cs.RO

Set ``S2_API_KEY`` for a much higher rate limit; unauthenticated access often answers 429, and requests back off and the run is
resumable (one ``chunk_NNNN.json`` per 500 ids). Output is ``<out>/citations.tsv``: arXiv id,
citation count, influential citation count. Recent papers have few citations, so use the counts
to rank papers that are at least a few months old, and say so when you do.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
from pathlib import Path

from eidothea import http

URL = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=citationCount,influentialCitationCount"
CHUNK = 500


def post(ids: list[str]) -> list[dict | None]:
    payload = json.dumps({"ids": [f"ARXIV:{i}" for i in ids]}).encode()
    headers = {"Content-Type": "application/json"}
    if os.environ.get("S2_API_KEY"):
        headers["x-api-key"] = os.environ["S2_API_KEY"]
    resp = http.request(URL, method="POST", headers=headers, data=payload, attempts=14)
    if resp.ok:
        return json.loads(resp.body)
    raise RuntimeError("giving up")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("catalog")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-created", default="9999-12-31", help="YYYY-MM-DD: skip papers created after this (default: none)")
    ap.add_argument("--primary", default="cs.RO", help="only papers whose primary category matches; '' for all")  # noqa: E501
    ap.add_argument("--skip", default=None, help="citations.tsv from an earlier run; its ids are not requested again")  # noqa: E501
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = []
    with gzip.open(args.catalog, "rt") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["created"] <= args.max_created and (
                    not args.primary or r["categories"].split()[0] == args.primary):
                ids.append(r["id"])
    if args.skip and Path(args.skip).exists():
        with open(args.skip) as fh:
            done = {line.split("\t")[0] for line in fh}
        ids = [i for i in ids if i not in done]
    print(f"{len(ids)} papers to look up in {-(-len(ids) // CHUNK)} requests", flush=True)
    for n in range(0, len(ids), CHUNK):
        fp = out / f"chunk_{n // CHUNK:04d}.json"
        if fp.exists():
            continue
        batch = ids[n:n + CHUNK]
        res = post(batch)
        fp.write_text(json.dumps([[i, r] for i, r in zip(batch, res, strict=True)]))
        print(f"chunk {n // CHUNK + 1}: {sum(1 for r in res if r)} found of {len(batch)}", flush=True)  # noqa: E501
    with open(out / "citations.tsv", "w") as g:
        g.write("id\tcitations\tinfluential\n")
        for fp in sorted(out.glob("chunk_*.json")):
            for i, r in json.loads(fp.read_text()):
                if r:
                    g.write(f"{i}\t{r.get('citationCount', 0)}\t{r.get('influentialCitationCount', 0)}\n")  # noqa: E501
    print("wrote", out / "citations.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
