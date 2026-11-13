"""Neuroscience / brain-inspired probes against the arXiv API: counts per half-year plus top papers.

    eidothea scan-arxiv-neuro --out /tmp/api/neuro
    eidothea build-neuro-catalog /tmp/api/neuro

Companion to ``scan_arxiv_topics.py`` (same machinery, same output layout) for a different question:
*which findings about how brains compute could make our networks cheaper or better?* Three groups:

* ``eff_*``  efficiency: sparse activity, dendrites, spikes, local learning rules, predictive coding,
  replay and consolidation, neuromodulation, plasticity, energy budgets, modularity, critical dynamics;
* ``cre_*``  creativity: divergent thinking, novelty and open-endedness, insight, analogy, the default
  mode network, how to measure creativity in models;
* ``rea_*``  reasoning: System 1 / System 2, latent and recurrent-depth reasoning, working memory,
  neuro-symbolic and compositional methods, cognitive maps and planning, metacognition.

Probes are phrased to keep the machine-learning side of each topic (an "and" with a model, network or
agent term) so that pure wet-lab neuroscience does not drown the counts. Output:
``<out>/<probe>.jsonl`` (top papers, full abstracts) and ``<out>/counts.json`` (per-window counts,
total, query). Requests are at least 3.5 seconds apart; finished probes are skipped on restart.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from pathlib import Path

from eidothea.probes.scan_arxiv_monthly import API, get, parse  # noqa: E402
from eidothea.probes.scan_arxiv_topics import ALL, WINDOWS  # noqa: E402

NET = '(abs:"neural network*" OR abs:"deep learning" OR abs:"deep network*" OR abs:"language model*" OR abs:"reinforcement learning" OR abs:"artificial neural")'

PROBES: dict[str, str] = {
    # --- efficiency: how brains spend little and learn fast
    "eff_sparse_activity": f'(abs:"sparse coding" OR abs:"activation sparsity" OR abs:"sparse activation*" OR abs:"sparse distributed representation*" OR abs:"k-winners") AND {NET}',
    "eff_dendritic": f'(abs:dendrite OR abs:dendritic) AND {NET}',
    "eff_spiking_event": '(abs:"spiking neural network*" OR abs:"event-driven" OR abs:neuromorphic) AND (abs:"reinforcement learning" OR abs:"robot*" OR abs:"control policy" OR abs:"language model*")',
    "eff_energy_budget": f'(abs:"energy efficien*" OR abs:"metabolic cost" OR abs:"energy-efficient" OR abs:"energy constraint*") AND (abs:brain OR abs:cortex OR abs:biological OR abs:neuroscience) AND {NET}',
    "eff_local_learning": f'(abs:"local learning rule*" OR abs:"Hebbian" OR abs:"forward-forward" OR abs:"biologically plausible" OR abs:"target propagation" OR abs:"feedback alignment") AND {NET}',
    "eff_predictive_coding": f'(abs:"predictive coding" OR abs:"free energy principle" OR abs:"active inference") AND {NET}',
    "eff_replay_consolidation": f'(abs:"hippocamp*" OR abs:"complementary learning systems" OR abs:"memory consolidation" OR abs:"sleep") AND (abs:replay OR abs:consolidation) AND {NET}',
    "eff_continual_plasticity": '(abs:"synaptic plasticity" OR abs:metaplasticity OR abs:"synaptic consolidation" OR abs:"catastrophic forgetting" OR abs:"loss of plasticity") AND (abs:brain OR abs:biological OR abs:neuroscience OR abs:"neuro-inspired" OR abs:"brain-inspired")',
    "eff_neuromodulation": f'(abs:neuromodulat* OR abs:dopamine OR abs:acetylcholine OR abs:serotonin OR abs:"three-factor") AND {NET}',
    "eff_dopamine_rl": '(abs:dopamine OR abs:"basal ganglia" OR abs:"reward prediction error" OR abs:"distributional reinforcement learning") AND (abs:brain OR abs:neural OR abs:biological) AND abs:"reinforcement learning"',
    "eff_brain_inspired_arch": f'(abs:"brain-inspired" OR abs:"neuro-inspired" OR abs:"neuroscience-inspired" OR abs:"bio-inspired") AND (abs:architecture OR abs:efficient OR abs:efficiency) AND {NET}',
    "eff_modularity_gating": f'(abs:"thalamus" OR abs:"thalamic" OR abs:"cortical column*" OR abs:"modular" OR abs:"sparse mixture") AND (abs:brain OR abs:cortex OR abs:"brain-inspired") AND {NET}',
    "eff_criticality_dynamics": f'(abs:"edge of chaos" OR abs:"self-organized criticality" OR abs:"critical dynamics" OR abs:"neural manifolds" OR abs:"continuous attractor" OR abs:"attractor network") AND {NET}',
    "eff_cerebellum": '(abs:cerebellum OR abs:cerebellar) AND (abs:"neural network*" OR abs:control OR abs:robot* OR abs:"learning")',
    "eff_grid_place_cells": f'(abs:"grid cell*" OR abs:"place cell*" OR abs:"cognitive map*" OR abs:"head direction") AND {NET}',
    "eff_active_sensing_attention": f'(abs:"foveat*" OR abs:"saccad*" OR abs:"active vision" OR abs:"retina" OR abs:"retinal") AND (abs:efficient OR abs:efficiency OR abs:"compute") AND {NET}',
    "eff_neural_scaling_sample_eff": f'(abs:"sample efficien*" OR abs:"data efficien*" OR abs:"few-shot") AND (abs:"brain" OR abs:"infant" OR abs:"developmental" OR abs:"child*") AND {NET}',
    "eff_pruning_development": f'(abs:"synaptic pruning" OR abs:"developmental pruning" OR abs:"critical period*" OR abs:"lottery ticket" OR abs:"structural plasticity") AND {NET}',
    "eff_stochastic_noise": f'(abs:"neural noise" OR abs:"synaptic noise" OR abs:"stochastic synapse*" OR abs:"dropout" OR abs:"probabilistic computation") AND (abs:brain OR abs:cortex OR abs:biological) AND {NET}',
    "eff_neural_data_alignment": '(abs:"fMRI" OR abs:"neural recordings" OR abs:"brain alignment" OR abs:"brain score" OR abs:"representational similarity") AND (abs:"language model*" OR abs:"vision model*" OR abs:"neural network*")',
    # --- creativity
    "cre_divergent_thinking": '(abs:creativity OR abs:creative OR abs:"divergent thinking") AND (abs:"language model*" OR abs:LLM OR abs:"neural network*" OR abs:"generative")',
    "cre_creativity_measurement": '(abs:"torrance" OR abs:"alternative uses" OR abs:"creativity benchmark" OR abs:"creativity evaluation" OR abs:"remote associates") AND (abs:"language model*" OR abs:LLM OR abs:model*)',
    "cre_novelty_open_endedness": '(abs:"open-endedness" OR abs:"open-ended" OR abs:"novelty search" OR abs:"quality-diversity" OR abs:"curiosity-driven" OR abs:"intrinsic motivation") AND (abs:agent* OR abs:"reinforcement learning" OR abs:"language model*")',
    "cre_insight_incubation": '(abs:"aha moment" OR abs:"creative insight" OR abs:"insight problem" OR abs:"incubation effect" OR abs:"mind wandering" OR abs:"default mode network") AND (abs:"neural network*" OR abs:"language model*" OR abs:"reinforcement learning")',
    "cre_analogy_blending": '(abs:analogy OR abs:analogical OR abs:"conceptual blending" OR abs:"structure mapping" OR abs:"cross-domain transfer") AND (abs:"language model*" OR abs:"neural network*" OR abs:computational)',
    "cre_creative_rl_exploration": '(abs:"exploration") AND (abs:"creative" OR abs:"novel behaviors" OR abs:"diverse skills" OR abs:"skill discovery") AND (abs:"reinforcement learning" OR abs:robot*)',
    "cre_scientific_discovery_ai": '(abs:"scientific discovery" OR abs:"hypothesis generation" OR abs:"idea generation" OR abs:"AI scientist") AND (abs:"language model*" OR abs:LLM OR abs:agent*)',
    "cre_creativity_diversity_collapse": '(abs:"mode collapse" OR abs:"homogeni*" OR abs:"diversity collapse" OR abs:"output diversity" OR abs:"semantic diversity") AND (abs:"language model*" OR abs:LLM OR abs:alignment OR abs:RLHF) AND (abs:creativ* OR abs:diversity)',
    # --- reasoning
    "rea_system1_system2": '(abs:"System 2" OR abs:"dual-process" OR abs:"fast and slow" OR abs:"dual process") AND (abs:"language model*" OR abs:LLM OR abs:"neural network*" OR abs:agent* OR abs:policy)',
    "rea_latent_recurrent_reasoning": '(abs:"latent reasoning" OR abs:"recurrent depth" OR abs:"looped transformer*" OR abs:"continuous thought" OR abs:"think in latent" OR abs:"adaptive computation" OR abs:"universal transformer" OR abs:"hierarchical reasoning model") AND (abs:reasoning OR abs:"language model*")',
    "rea_working_memory": '(abs:"working memory" OR abs:"prefrontal cortex" OR abs:"prefrontal") AND (abs:"neural network*" OR abs:"language model*" OR abs:transformer* OR abs:"reinforcement learning")',
    "rea_neurosymbolic_compositional": '(abs:"neuro-symbolic" OR abs:"neurosymbolic" OR abs:"compositional generali*" OR abs:"program synthesis" OR abs:"systematic generali*") AND (abs:reasoning OR abs:abstraction)',
    "rea_abstraction_arc": '(abs:"ARC-AGI" OR abs:"abstraction and reasoning corpus" OR abs:"abstract reasoning" OR abs:"fluid intelligence") AND (abs:"language model*" OR abs:"neural network*" OR abs:"test-time")',
    "rea_planning_cognitive_map": '(abs:"cognitive map*" OR abs:"mental simulation" OR abs:"model-based planning" OR abs:"successor representation" OR abs:"hippocampal planning") AND (abs:"neural network*" OR abs:agent* OR abs:"reinforcement learning")',
    "rea_metacognition_uncertainty": '(abs:metacognit* OR abs:"confidence calibration" OR abs:"know what they know" OR abs:"self-monitoring" OR abs:"knowing when to think") AND (abs:"language model*" OR abs:LLM OR abs:"neural network*" OR abs:agent*)',
    "rea_adaptive_compute": '(abs:"adaptive computation" OR abs:"early exit*" OR abs:"dynamic depth" OR abs:"think harder" OR abs:"compute-adaptive" OR abs:"overthinking" OR abs:"token budget") AND (abs:reasoning OR abs:"language model*" OR abs:policy)',
    "rea_brain_llm_reasoning": '(abs:brain OR abs:neuroscience OR abs:cognitive) AND (abs:reasoning) AND (abs:"language model*" OR abs:LLM) AND (abs:"neural" OR abs:"mechanism*" OR abs:"circuit*" OR abs:"interpretab*")',
    "rea_causal_inference_world_models": '(abs:"causal reasoning" OR abs:"intuitive physics" OR abs:"world model") AND (abs:"infant" OR abs:"child*" OR abs:"developmental" OR abs:"cognitive science" OR abs:"human-like")',
    # --- bridge: embodied and robot learning from neuroscience
    "bri_neuro_robot_control": '(abs:"brain-inspired" OR abs:"neuro-inspired" OR abs:neuromorphic OR abs:"neuroscience") AND (abs:"robot*" OR abs:"manipulation" OR abs:"motor control") AND (abs:learning OR abs:policy)',
    "bri_motor_primitives_synergies": '(abs:"motor primitive*" OR abs:"muscle synerg*" OR abs:"motor cortex" OR abs:"motor learning") AND (abs:"neural network*" OR abs:"robot*" OR abs:"reinforcement learning")',
    "bri_embodied_cognition": '(abs:"embodied" OR abs:"sensorimotor") AND (abs:brain OR abs:cortex OR abs:"neuroscience") AND (abs:"learning" OR abs:"policy")',
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=100)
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
