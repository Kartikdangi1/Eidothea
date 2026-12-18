"""Taxonomy of uncertainty quantification (A) and black-box-to-white-box methods (B) for neural networks.

Used by ``analyze-sweep --taxonomy uq_whitebox`` and ``graph build --taxonomy uq_whitebox``.
Each entry is ``(id, group, label, regex)``; a paper can carry many tags. As in the other taxonomies the
regexes favour recall over precision: they are a triage aid for counting and choosing what to read.

Group A covers the ways a network can say how unsure it is (Bayesian, ensembles, distance-aware,
calibration, conformal, OOD, LLM confidence) and their use in control and safe RL. Group B covers the
ways to replace or bound a network with something deterministic and checkable (distillation into trees
or programs, symbolic regression, mechanistic interpretability, formal verification, runtime assurance
and shielding). A paper tagged in both groups is a candidate *bridge* (``graph.group_bridges``).

The probe set of the same name holds the arXiv queries that ``eidothea harvest-arxiv-queries --set
uq_whitebox`` runs to build the corpus; the taxonomy then re-tags every harvested paper on its own,
independently of which query found it.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. uncertainty quantification
    ("uq_general", "A uncertainty", "Uncertainty quantification (general, epistemic/aleatoric)",
     r"uncertainty quantification|epistemic uncertaint|aleatoric|predictive uncertaint|uncertainty estimat"),
    ("bnn_vi", "A uncertainty", "Bayesian neural networks and variational inference",
     r"bayesian neural net|bayesian deep learning|bayes by backprop|variational (inference|bayes).{0,60}(neural|network|weights)|weight uncertaint|posterior over (the )?weights|function-space (prior|posterior|inference)"),
    ("mc_dropout", "A uncertainty", "MC dropout",
     r"mc[- ]dropout|monte[- ]carlo dropout|dropout as a bayesian|concrete dropout"),
    ("ensembles", "A uncertainty", "Deep ensembles and ensemble disagreement",
     r"deep ensemble|ensemble disagreement|ensembles? of (neural )?(networks|critics|models|q-functions|dynamics)|bootstrapped (dqn|ensemble)|batchensemble|ensemble[- ]based uncertaint"),
    ("laplace_swag", "A uncertainty", "Laplace approximation and SWAG",
     r"laplace approximation|linearized laplace|laplace redux|\bswag\b.{0,80}(bayes|uncertaint|posterior|gaussian)|swa-gaussian|stochastic weight averaging[- ]gaussian|last[- ]layer (laplace|bayes)"),
    ("evidential", "A uncertainty", "Evidential deep learning and prior networks",
     r"evidential (deep learning|regression|neural|uncertaint)|subjective logic|(prior|posterior) networks?\b.{0,80}uncertaint|uncertaint.{0,80}(prior|posterior) networks?\b|dirichlet (prior|distribution).{0,40}uncertaint"),
    ("distance_aware", "A uncertainty", "Distance-aware single-pass models (SNGP, DUQ, DDU)",
     r"\bsngp\b|spectral[- ]normali[sz]ed neural gaussian|\bduq\b|\bddu\b|deterministic uncertainty|distance[- ]aware.{0,40}(uncertaint|network|model|output layer)|single[- ]forward[- ]pass uncertaint|single[- ]pass uncertaint"),
    ("calibration", "A uncertainty", "Calibration (temperature scaling, ECE)",
     r"temperature scaling|expected calibration error|\bece\b|miscalibrat|confidence calibration|well[- ]calibrated|calibrat(ion|ed) of (deep|neural)|calibrated (confidence|probabilit|uncertaint)"),
    ("conformal", "A uncertainty", "Conformal prediction (split, full, CQR)",
     r"conformal (prediction|predictor|inference|regression|classification|set)|split conformal|conformali[sz]ed|conformal quantile"),
    ("conformal_adaptive", "A uncertainty", "Adaptive/online conformal and conformal risk control",
     r"adaptive conformal|online conformal|conformal risk control|learn then test|conformal.{0,60}(distribution shift|non-?exchangeab|covariate shift)|weighted conformal|conformal.{0,40}(time series|sequential)"),
    ("conformal_control", "A uncertainty", "Conformal prediction for control, planning and RL",
     r"conformal (prediction|predictor|inference|risk|set|region|quantile|calibration|shield|decision|safety|monitor).{0,100}(control|planning|planner|reinforcement learning|robot|trajector|model predictive|\bmpc\b|safe|reachab|motion)|(control|planning|robot|trajector|reinforcement learning|safe).{0,100}conformal (prediction|predictor|inference|risk|set|region|quantile|calibration|shield)|conformal(ly|i[sz]ed)? (shield|safety|control barrier)"),
    ("ood", "A uncertainty", "Out-of-distribution, anomaly and novelty detection",
     r"out[- ]of[- ]distribution|\bood\b|novelty detection|open[- ]set recognition|distribution shift detection|anomaly detection.{0,40}(neural|deep|learned)"),
    ("llm_uq", "A uncertainty", "Uncertainty in LLMs (semantic entropy, verbalized confidence)",
     r"semantic entropy|verbali[sz]ed (confidence|uncertaint|probabilit)|(uncertaint|confidence (estimat|calibrat)|calibration).{0,60}(llm|large language model|language model)|(llm|large language model|language model)s?.{0,60}(uncertaint|confidence estimat|calibrat)|hallucination detection"),
    ("uq_control", "A uncertainty", "Uncertainty-aware control, planning and MPC",
     r"uncertainty[- ]aware (control|planning|mpc|model predictive|navigation|policy|polic)|(epistemic|model) uncertaint.{0,60}(control|planning|mpc|model predictive|policy|dynamics model)|probabilistic ensembles? .{0,30}trajectory|\bpets\b|chance[- ]constrained"),
    ("uq_rl", "A uncertainty", "Uncertainty in RL (critic ensembles, pessimism, exploration)",
     r"(uncertaint|ensemble).{0,60}(reinforcement learning|q-function|critic|value function)|(reinforcement learning|q-function|critic).{0,60}(uncertaint|ensemble)|pessimis.{0,40}(offline|value|q)|randomized prior"),
    ("safe_rl_filter", "A uncertainty", "Safe RL and safety filters (CBF, HJ reachability)",
     r"safe reinforcement learning|safe (rl|exploration)|constrained (rl|reinforcement learning|mdp|policy optimization)|safety filter|control barrier function|\bcbfs?\b|hamilton[- ]jacobi|predictive safety filter|safe set|safety[- ]critical control"),
    # --- B. black box to white box with deterministic code
    ("interp_general", "B white box", "Interpretability and explainability (general)",
     r"interpretab|explainab|\bxai\b|white[- ]box|glass[- ]box|transparent (model|polic)"),
    ("distill_tree", "B white box", "Distilling networks into trees and rules",
     r"(distill|extract|convert|translat).{0,60}(decision tree|\brules?\b|soft tree|oblique tree|if-then)|decision[- ]tree polic|tree[- ]based polic|\bviper\b.{0,60}(polic|tree|imitation)|rule extraction|rule[- ]based surrogate|soft decision tree"),
    ("prog_policy", "B white box", "Programmatic policies and programmatic RL",
     r"programmatic(ally)? (interpretable|reinforcement|polic|controller|state machine)|policies as programs|polic(y|ies) (as|in) (a )?(program|code|dsl)|\bpirl\b|program[- ]guided|programmatic"),
    ("neurosymbolic", "B white box", "Neurosymbolic methods and program synthesis",
     r"neuro[- ]?symbolic|program synthesis|program induction|inductive logic programming|differentiable (logic|program)|symbolic (program|reasoning).{0,40}neural"),
    ("code_policy", "B white box", "LLM-written policies and controllers as code",
     r"code as polic|code-as-polic|(llm|language model)s?.{0,80}(generat|writ|synthesi).{0,40}(code|program).{0,80}(robot|polic|control|reward)|(robot|control) (code|program) generation|reward (function )?code|policy code"),
    ("llm_orchestrate", "B white box", "Generalist model writes or orchestrates explicit plans (LLM+PDDL, skill orchestration)",
     r"\bpddl\b|(llm|language model)s?.{0,80}(planning domain|symbolic planner|classical planner|task planner)|(planner|planning).{0,40}(llm|large language model)|(llm|language model)s?.{0,60}(orchestrat|select|sequenc|invok|call).{0,40}(skill|primitive|polic|controller|tool)|hierarchical.{0,40}(llm|vlm).{0,40}(low-level|policy|controller)"),
    ("symreg", "B white box", "Symbolic regression and equation discovery (PySR, AI Feynman, KANs)",
     r"symbolic regression|\bpysr\b|ai feynman|equation discovery|discover(ing|y of)? (governing )?equations|\bsindy\b|sparse identification of nonlinear|kolmogorov[- ]arnold|\bkans?\b"),
    ("mech_interp", "B white box", "Mechanistic interpretability (circuits, SAEs)",
     r"mechanistic interpretab|sparse autoencoder|\bsaes?\b|monosemantic|superposition|induction head|activation patching|causal tracing|circuit (discovery|analysis)|transcoder|attribution graph"),
    ("compile_transformer", "B white box", "Compiling transformers to and from code (RASP, Tracr)",
     r"\brasp\b.{0,60}(program|language|transformer)|(program|language|transformer).{0,60}\brasp\b|\btracr\b|transformer programs|thinking like transformers|compil.{0,40}(into|to) (a )?transformer|transformer.{0,40}(compil|decompil)|weights from (a )?program"),
    ("verif_complete", "B white box", "Complete NN verification (SMT/MILP: Reluplex, Marabou)",
     r"reluplex|marabou|neural network verification|verif(y|ying|ication of) (deep )?neural|(smt|milp|mixed[- ]integer).{0,60}neural network|complete verifi|formal verification.{0,60}neural|verified neural"),
    ("verif_bound", "B white box", "Bound propagation, abstract interpretation, certified robustness",
     r"\bcrown\b|alpha-beta-crown|bound propagation|\bibp\b|abstract interpretation|deeppoly|zonotope|certified (robust|defen|training|radius)|randomi[sz]ed smoothing|lipschitz.{0,40}certif|provabl[ey] robust"),
    ("verif_closed_loop", "B white box", "Closed-loop verification and reachability of NN controllers",
     r"reachab.{0,60}neural|neural network control(ler|led)? system|closed[- ]loop (verification|reachab)|verif.{0,60}(neural|learned) (network )?controller|\bnncs\b|\bnnv\b|polar[- ]express|neural lyapunov|neural barrier certificate|neural certificate"),
    ("rta_shield", "B white box", "Runtime assurance, simplex architectures and shielding",
     r"simplex architecture|black[- ]box simplex|runtime assurance|run[- ]time assurance|\bshield(s|ed|ing)?\b.{0,80}(safe|reinforcement learning|polic|agent|controller)|safe(ty)?.{0,40}\bshield|runtime (monitor|verification|safety)|safety monitor|fallback controller|safe fallback|backup (controller|policy)"),
    ("certified_extraction", "B white box", "Certified or verified extraction of policies",
     r"(verif|certif|provabl|guarantee).{0,80}(polic|controller|program|tree).{0,60}(extract|distill)|(extract|distill).{0,60}(polic|controller|program|tree).{0,80}(verif|certif|provabl|guarantee)|verifiabl[ey] (polic|controller)|verified polic|policy verification"),
]

# Every pattern is lowercase ASCII (tests/test_taxonomy.py), so the text is lowercased once and matched
# without re.I.
_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}

