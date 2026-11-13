"""Topic probes against the arXiv API: counts per half-year plus the top relevance-ranked papers.

    eidothea scan-arxiv-topics --out /tmp/api/topics

For each probe in ``PROBES`` (cross-field machine-learning and LLM techniques that could transfer to
robot policies, plus robotics-specific gaps) this records, over the last two years,

* the number of matching papers in each half-year window (is the topic growing?), and
* the ``--top`` most relevant papers (arXiv relevance ranking) with full abstracts.

Output: ``<out>/<probe>.jsonl`` (top papers) and ``<out>/counts.json``. Requests are at least 3.5
seconds apart and 429s back off, so the whole run takes a few minutes. Probes already written are
skipped, so it resumes after a restart.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

from eidothea.probes.scan_arxiv_monthly import API, get, parse  # noqa: E402

WINDOWS = [("2024-10 to 2025-03", "202410010000", "202503312359"),
           ("2025-04 to 2025-09", "202504010000", "202509302359"),
           ("2025-10 to 2026-03", "202510010000", "202603312359"),
           ("2026-04 to 2026-10", "202604010000", "202610312359")]
ALL = ("202410010000", "202610312359")

PROBES: dict[str, str] = {
    # --- transfer from LLM / general ML
    "tt_scaling_verifier": '(abs:"test-time scaling" OR abs:"inference-time scaling" OR abs:"best-of-N") AND (abs:verifier OR abs:"reward model" OR abs:"process reward")',
    "bon_distillation": '(abs:"best-of-N") AND (abs:distillation OR abs:distill OR abs:amortiz* OR abs:"fine-tun*")',
    "speculative_continuous": '(abs:"speculative decoding" OR abs:"speculative sampling" OR abs:"draft model") AND (abs:diffusion OR abs:"flow matching" OR abs:"continuous" OR abs:policy)',
    "few_step_generation_rl": '(abs:"consistency model" OR abs:"mean flow" OR abs:"MeanFlow" OR abs:"shortcut model" OR abs:"flow map" OR abs:"one-step generat*") AND (abs:"reinforcement learning" OR abs:policy)',
    "flow_diffusion_rl": '(abs:"flow matching" OR abs:diffusion) AND (abs:"policy gradient" OR abs:"reinforcement learning" OR abs:"Q-learning" OR abs:"actor-critic")',
    "grpo_continuous": '(abs:GRPO OR abs:"group relative" OR abs:RLVR) AND (abs:diffusion OR abs:"flow matching" OR abs:"continuous control" OR abs:robot*)',
    "quantization_rl_policy": '(abs:quantization OR abs:"low-bit" OR abs:"post-training quantization") AND (abs:"reinforcement learning" OR abs:"diffusion policy" OR abs:"robot policy" OR abs:"action expert")',
    "offline_to_online": '(abs:"offline-to-online" OR abs:"offline to online" OR abs:RLPD) AND abs:"reinforcement learning"',
    "action_chunk_rl_general": '(abs:"action chunk*" OR abs:"temporally extended action*" OR abs:"Q-chunking") AND abs:"reinforcement learning"',
    "offpolicy_scaling_plasticity": '(abs:"off-policy" OR abs:"actor-critic") AND (abs:"batch normalization" OR abs:"weight normalization" OR abs:plasticity OR abs:"update-to-data" OR abs:"scaling network" OR abs:"layer normalization")',
    "world_model_policy_eval": '(abs:"world model") AND (abs:"policy evaluation" OR abs:"policy ranking" OR abs:"evaluate policies" OR abs:"policy improvement in imagination")',
    "research_agents": '(abs:"autonomous research" OR abs:"AI scientist" OR abs:"research agent" OR abs:"automated machine learning research")',
    "eval_statistics_policies": '(abs:"robot policy" OR abs:"robot policies" OR abs:"robotic policies") AND (abs:statistical OR abs:"confidence interval" OR abs:"sequential test*" OR abs:"paired" OR abs:"evaluation variance")',
    "sim_diversity_scaling": '(abs:"data scaling" OR abs:"scaling law*") AND (abs:robot* OR abs:manipulation) AND (abs:diversity OR abs:simulation OR abs:procedural)',
    # --- robotics-specific gaps
    "perturbation_benchmarks": '(abs:LIBERO OR abs:"manipulation benchmark") AND (abs:perturbation OR abs:robustness OR abs:generalization OR abs:memoriz*)',
    "task_decomposition_vlm": '(abs:"task decomposition" OR abs:"subgoal" OR abs:"skill chaining" OR abs:"skill sequencing") AND (abs:VLM OR abs:LLM OR abs:"language model") AND abs:robot*',
    "learned_trigger_intervention": '(abs:"when to intervene" OR abs:"intervention prediction" OR abs:"failure prediction" OR abs:"failure detection") AND abs:robot*',
    "latency_async_inference": '(abs:asynchronous OR abs:latency OR abs:"inference delay") AND (abs:"action chunk*" OR abs:"robot policy" OR abs:VLA)',
    "cpu_edge_robot_inference": '(abs:"edge device*" OR abs:"on-device" OR abs:CPU OR abs:"Raspberry Pi" OR abs:Jetson) AND (abs:VLA OR abs:"robot policy" OR abs:"diffusion policy")',
    "small_data_rl_robot_sim": '(abs:"sample-efficient" OR abs:"sample efficient") AND (abs:"robot*" AND abs:"reinforcement learning") AND (abs:"demonstration*")',
    "cross_embodiment_sim": '(abs:"cross-embodiment" OR abs:"multi-embodiment") AND (abs:simulation OR abs:procedural OR abs:"morphology")',
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=120)
    ap.add_argument("--only", nargs="*", default=None)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    counts_path = out / "counts.json"
    counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
    for name, q in PROBES.items():
        if args.only and name not in args.only:
            continue
        if (out / f"{name}.jsonl").exists() and name in counts:
            continue
        per = []
        for label, a, b in WINDOWS:
            params = {"search_query": f"({q}) AND submittedDate:[{a} TO {b}]", "start": 0,
                      "max_results": 1}
            _, total = parse(get(f"{API}?{urllib.parse.urlencode(params)}"))
            per.append([label, total])
        params = {"search_query": f"({q}) AND submittedDate:[{ALL[0]} TO {ALL[1]}]", "start": 0,
                  "max_results": args.top, "sortBy": "relevance", "sortOrder": "descending"}
        rows, total = parse(get(f"{API}?{urllib.parse.urlencode(params)}"))
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        counts[name] = {"windows": per, "total": total, "query": q}
        counts_path.write_text(json.dumps(counts, indent=1))
        print(f"{name}: total {total}; per window {[c for _, c in per]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
