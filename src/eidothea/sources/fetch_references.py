"""Fetch each paper's reference list from the Semantic Scholar batch API (citation *edges*).

    eidothea fetch-references data/sweeps/robotics/catalog.tsv.gz --out data/refs

``fetch-citations`` gets counts; this gets who cites whom, which ``eidothea graph`` needs.
Writes ``references.tsv`` with ``src<TAB>dst`` arXiv ids (references without an arXiv id are
counted in ``stats.json`` and skipped). Resumable: a finished chunk is not requested again.
At least 3 s between requests; an API key is read from ``S2_API_KEY`` if set.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import subprocess
import sys
import time
from pathlib import Path

URL = "https://api.semanticscholar.org/graph/v1/paper/batch?fields=externalIds,references.externalIds"
CHUNK = 100  # reference lists are large; the API caps the response size, not just the id count
USER_AGENT = "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)"


def post(ids: list[str]) -> list:
    payload = json.dumps({"ids": [f"ARXIV:{i}" for i in ids]})
    cmd = ["curl", "-sS", "-m", "120", "-A", USER_AGENT, "-X", "POST", URL,
           "-H", "Content-Type: application/json", "-d", payload, "-w", "\n__HTTP__%{http_code}"]
    if os.environ.get("S2_API_KEY"):
        cmd += ["-H", f"x-api-key: {os.environ['S2_API_KEY']}"]
    for attempt in range(1, 9):
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=140)
        body, _, code = p.stdout.rpartition("\n__HTTP__")
        if code.strip() == "200":
            return json.loads(body)
        wait = min(15.0 * attempt, 120.0)
        print(f"  http {code.strip() or '0'}; waiting {wait:.0f}s (attempt {attempt})", flush=True)
        time.sleep(wait)
    raise RuntimeError("giving up")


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
        time.sleep(3.0)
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
