"""Share of scanned papers per research trend, first six months of the window vs last six.

    eidothea scan-arxiv-papers --days 730 --out-dir /tmp/scan --no-cache
    eidothea trend-counts /tmp/scan

Dedupes papers across buckets, matches a regex per trend against title + abstract, and prints the
share of papers matching in the first and last six months of the window. Rough by construction:
the scan buckets are this repo's own queries, the early window is small (a few hundred papers),
regexes are keywords, and a share can fall just because other topics grew faster.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

TRENDS = {
    "GRPO / group-relative / RLVR": r"grpo|group relative|verifiable reward|policy gradient.*flow|flow.*policy gradient",
    "test-time compute / steering": r"test-time|inference-time|best-of-n|verifier|steering",
    "agentic / coding agent / LLM agent": r"agentic|coding agent|llm agent|llm-driven|code generation",
    "human video / egocentric": r"egocentric|human video|ego-?exo|human-to-robot",
    "reward / progress model": r"reward model|progress (reward|estimat)|process reward|success detector|verifier",
    "world model / WAM": r"world (action )?model|world-action",
    "real-time / async chunking": r"real-time chunk|asynchronous|streaming|latency|inference delay|rtc",
    "real-world RL / online post-training": r"real-world (rl|reinforcement)|online (rl|reinforcement)|post-training|fleet",
    "one/few-step, distillation": r"one-step|few-step|single-step generation|distill|meanflow|mean flow|consistency model|shortcut",
    "uncertainty / abstain / conformal": r"conformal|abstain|abstention|calibrat|uncertainty",
    "continual / forgetting": r"continual|lifelong|forgetting",
    "tactile / force": r"tactile|force-aware|contact-rich",
    "safety filter / CBF": r"safety filter|barrier function|cbf|safe rl|constrained",
    "quantization / efficient inference (noisy)": r"quantiz|int8|int4|low-bit|speculative|kv[- ]cache|on-device|edge",
    "sim-to-real / digital twin / real2sim": r"sim-to-real|digital twin|real-to-sim|real2sim|gaussian splat",
    "humanoid": r"humanoid",
}


def main(scan_dir: str) -> None:
    data = json.loads((Path(scan_dir) / "arxiv_papers.json").read_text())
    papers = {}
    for rows in data.values():
        for p in rows:
            papers[re.sub(r"v\d+$", "", p["arxiv_id"])] = p
    total: collections.Counter[str] = collections.Counter()
    hits: collections.defaultdict[str, collections.Counter[str]] = collections.defaultdict(
        collections.Counter)
    for p in papers.values():
        month = p["published"][:7]
        total[month] += 1
        text = (p["title"] + " " + p["summary"]).lower()
        for name, rx in TRENDS.items():
            if re.search(rx, text):
                hits[name][month] += 1
    months = sorted(total)
    first, last = months[:6], months[-6:]
    n_first, n_last = (sum(total[m] for m in w) for w in (first, last))
    print(f"{len(papers)} unique papers, {months[0]} to {months[-1]}; "
          f"first six months n={n_first}, last six n={n_last}")
    rows = []
    for name in TRENDS:
        a = sum(hits[name][m] for m in first) / n_first * 100
        b = sum(hits[name][m] for m in last) / n_last * 100
        rows.append((b / a if a else float("inf"), name, a, b, sum(hits[name][m] for m in last)))
    for ratio, name, a, b, n in sorted(rows, reverse=True):
        print(f"{name:44s} {a:5.1f}% -> {b:5.1f}%  x{ratio:.1f}  (n last six = {n})")


if __name__ == "__main__":
    main(sys.argv[1])
