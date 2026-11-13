"""Triage a scan_arxiv_papers.py output into a ranked catalog.

    eidothea scan-arxiv-papers --days 730 --out-dir /tmp/scan --no-cache
    eidothea build-literature-catalog /tmp/scan

Dedupes papers across buckets, scores title+abstract by weighted keyword themes (action chunking,
candidate selection, human intervention, chaining, offline-to-online RL, quantization, humanoid,
...), and writes the full ranked list (``literature_catalog_2026-10.tsv``). Keyword scoring is a
triage aid, not a relevance judgement: low scores can still matter, so the TSV keeps every paper.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from eidothea.paths import data_dir

OUT = data_dir()
THEMES = [
    (r"action chunk|q-chunk|chunked", 3, "chunk"),
    (r"best-of-n|best of n|best-of-\d+|candidate actions?|rejection sampling|test-time "
     r"(scaling|steering|selection)|value-guided|q-guided|critic-guided|re-?ranking", 3, "select"),
    (r"flow[- ]matching|flow polic|rectified flow|flow q-learning|one-step (policy|flow)|"
     r"diffusion polic", 2, "flow"),
    (r"human-in-the-loop|human intervention|intervention|hg-dagger|dagger|shared autonomy|"
     r"human feedback|human correction", 3, "hil"),
    (r"skill chain|chaining|sequential (skill|subtask)|long-horizon|subtask|multi-stage|"
     r"stage-wise|skill transition|seam", 2, "chain"),
    (r"rlpd|offline-to-online|offline to online|online fine-?tun|demonstration-?(seeded|guided)|"
     r"sample[- ]efficient (rl|reinforcement)|real-world (rl|reinforcement)|residual", 2, "rl"),
    (r"quantiz|int8|int4|low-bit|w4a|post-training quantization|\bptq\b|\bqat\b", 3, "quant"),
    (r"multi-horizon|n-step|horizon critic|temporal abstraction|distributional", 1, "critic"),
    (r"libero", 1, "libero"),
    (r"humanoid|whole-body|bipedal|unitree|\bg1\b|\bh1\b", 3, "humanoid"),
    (r"reinforcement learning|\brl\b|actor-critic|q-learning|q-function|critic", 1, "rlgen"),
]


def main(scan_dir: str) -> None:
    data = json.loads((Path(scan_dir) / "arxiv_papers.json").read_text())
    papers: dict[str, dict] = {}
    for bucket, rows in data.items():
        for p in rows:
            pid = re.sub(r"v\d+$", "", p["arxiv_id"])
            papers.setdefault(pid, dict(p, id=pid, buckets=[]))["buckets"].append(bucket)
    for p in papers.values():
        text = (p["title"] + " " + p["summary"]).lower()
        hit = {n: w for r, w, n in THEMES if re.search(r, text)}
        p["score"], p["themes"] = sum(hit.values()), sorted(hit)
    ranked = sorted(papers.values(), key=lambda p: (-p["score"], p["id"]), reverse=False)
    tsv = ["arxiv_id\tdate\tscore\tthemes\ttitle"]
    for p in ranked:
        tsv.append(f"{p['id']}\t{p['published']}\t{p['score']}\t{','.join(p['themes'])}\t"
                   f"{p['title'].replace(chr(9), ' ')}")
    (OUT / "literature_catalog_2026-10.tsv").write_text("\n".join(tsv) + "\n")

    print(len(papers), "papers written to literature_catalog_2026-10.tsv")


if __name__ == "__main__":
    main(sys.argv[1])
