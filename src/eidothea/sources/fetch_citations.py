"""Fetch citation counts from the Semantic Scholar batch API for papers in a sweep catalog.

    eidothea fetch-citations data/sweeps/robotics/catalog.tsv.gz --out data/cites --primary cs.RO

Unauthenticated access is rate limited and often answers 429; requests back off and the run is
resumable (one ``chunk_NNNN.json`` per 500 ids). Output is ``<out>/citations.tsv``: arXiv id,
citation count, influential citation count. Recent papers have few citations, so use the counts
to rank papers that are at least a few months old, and say so when you do.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import subprocess
import sys
import time
from pathlib import Path

URL = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=citationCount,influentialCitationCount"
CHUNK = 500


def post(ids: list[str]) -> list[dict | None]:
    payload = json.dumps({"ids": [f"ARXIV:{i}" for i in ids]})
    for attempt in range(1, 15):
        p = subprocess.run(
            ["curl", "-sS", "-m", "120", "-A", "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)", "-X", "POST", URL,
             "-H", "Content-Type: application/json", "-d", payload, "-w", "\n__HTTP__%{http_code}"],
            capture_output=True, text=True, timeout=140)
        body, _, code = p.stdout.rpartition("\n__HTTP__")
        if code.strip() == "200":
            return json.loads(body)
        wait = min(15.0 * attempt, 120.0)
        print(f"  http {code.strip() or '0'}; waiting {wait:.0f}s (attempt {attempt})", flush=True)
        time.sleep(wait)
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
        time.sleep(3.0)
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
