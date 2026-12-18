"""Fetch each paper's reference list from the Semantic Scholar batch API (citation *edges*).

    eidothea fetch-references data/sweeps/robotics/catalog.tsv.gz --out data/refs

``fetch-citations`` gets counts; this gets who cites whom, which ``eidothea graph`` needs.
Writes ``references.tsv`` with ``src<TAB>dst`` arXiv ids (references without an arXiv id are
counted in ``stats.json`` and skipped). Resumable: a finished chunk is not requested again.
Paced by ``eidothea.http``; an API key is read from ``S2_API_KEY`` if set.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from pathlib import Path

from eidothea import config, http

URL = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=externalIds,references.externalIds"
CHUNK = 100  # reference lists are large; the API caps the response size, not just the id count


def post(ids: list[str]) -> list:
    """One batch request (paced and retried by ``eidothea.http``; the key goes in a header on stdin)."""
    return http.post_json(URL, {"ids": [f"ARXIV:{i}" for i in ids]}, headers=config.s2_headers(),
                          timeout=120, attempts=8)


def edges(batch: list[str], result: list) -> tuple[list[tuple[str, str]], int]:
    """``(src, dst)`` arXiv pairs from one API response, plus the count of non-arXiv references."""
    out, skipped = [], 0
    for src, rec in zip(batch, result, strict=True):
        for ref in (rec or {}).get("references") or []:
            dst = ((ref or {}).get("externalIds") or {}).get("ArXiv")
            if dst:
                out.append((src, dst))
            else:
                skipped += 1
    return out, skipped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("catalog", help="catalog.tsv[.gz] with an 'id' column")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="only the first N ids (0 = all)")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if args.catalog.endswith(".gz") else open
    with opener(args.catalog, "rt") as f:
        ids = [r["id"] for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)]
    if args.limit:
        ids = ids[: args.limit]
    print(f"{len(ids)} papers in {-(-len(ids) // CHUNK)} requests", flush=True)
    for n in range(0, len(ids), CHUNK):
        fp = out / f"chunk_{n // CHUNK:05d}.json"
        if fp.exists():
            continue
        batch = ids[n : n + CHUNK]
        fp.write_text(json.dumps([batch, post(batch)]))
        print(f"chunk {n // CHUNK + 1} done", flush=True)
    total = skipped = 0
    with open(out / "references.tsv", "w") as g:
        g.write("src\tdst\n")
        for fp in sorted(out.glob("chunk_*.json")):
            batch, result = json.loads(fp.read_text())
            pairs, miss = edges(batch, result)
            skipped += miss
            total += len(pairs)
            g.writelines(f"{s}\t{d}\n" for s, d in pairs)
    (out / "stats.json").write_text(json.dumps({"edges": total, "non_arxiv_references": skipped}))
    print(f"wrote {total} edges ({skipped} references without an arXiv id skipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
