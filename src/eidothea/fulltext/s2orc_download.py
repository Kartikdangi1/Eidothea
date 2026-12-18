"""Download the S2ORC full-text dataset from the Semantic Scholar Datasets API (needs ``S2_API_KEY``).

    export S2_API_KEY=...           # free from semanticscholar.org/product/api
    eidothea fetch-s2orc --out data/s2orc --max-files 2
    eidothea fetch-fulltext --catalog catalog.tsv.gz --s2orc data/s2orc

S2ORC holds the parsed full text of the open-access papers Semantic Scholar knows, split into
sections and paragraphs, so papers found there need no PDF parsing and no per-paper request. The
whole dataset is large (many shards of gzipped JSON lines); ``--max-files`` downloads a few shards to
try it first. Shards already on disk are skipped. The download links expire after a while: rerun the
command for fresh ones. Licence: ODC-By 1.0, with each paper under its own licence.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

from eidothea import http

API = "https://api.semanticscholar.org/datasets/v1"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea fetch-s2orc", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="directory for the shards")
    ap.add_argument("--release", default="latest", help="release id (default: latest)")
    ap.add_argument("--dataset", default="s2orc", help="dataset name (default: s2orc)")
    ap.add_argument("--max-files", type=int, default=0, help="download at most this many shards (0 = all)")
    args = ap.parse_args(argv)
    key = os.environ.get("S2_API_KEY")
    if not key:
        print("S2_API_KEY is not set: request a free key at https://www.semanticscholar.org/product/api",
              file=sys.stderr)
        return 2
    resp = http.get(f"{API}/release/{args.release}/dataset/{args.dataset}", headers={"x-api-key": key})
    if not resp.ok:
        print(f"Semantic Scholar answered http {resp.status}: {resp.text()[:200]}", file=sys.stderr)
        return 1
    files = json.loads(resp.body).get("files") or []
    if args.max_files:
        files = files[:args.max_files]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for n, url in enumerate(files, 1):
        name = Path(urllib.parse.urlsplit(url).path).name or f"shard_{n:04d}.gz"
        dest = out / name
        if dest.exists():
            continue
        print(f"[{n}/{len(files)}] {name}", flush=True)
        part = dest.with_suffix(dest.suffix + ".part")
        p = subprocess.run(["curl", "-sS", "-L", "--fail", "-C", "-", "-o", str(part), url], check=False)
        if p.returncode != 0:
            print(f"  failed (curl exit {p.returncode}); rerun to resume", file=sys.stderr)
            return 1
        part.rename(dest)
    print(f"{len(files)} shards in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
