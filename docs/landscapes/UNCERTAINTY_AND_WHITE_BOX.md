# Uncertainty quantification and black-box-to-white-box methods for neural networks

A literature landscape built with Eidothea on 2026-12-08, for a safety layer that sits between a learned
component and a physical device.

Two questions:

- **A. Uncertainty:** how can a network say how unsure it is, with what guarantee, and how has that been used
  in control, planning and safe RL?
- **B. White box:** how can a network be replaced, bounded or supervised by something deterministic and
  checkable (trees, rules, programs, equations, verified bounds, a simplex switch, a shield)? Including the
  newer pattern where a generalist model *writes or orchestrates* explicit code or plans.

Evidence labels: **[S]** computed from the scan (counts, citation numbers); **[M]** read from the arXiv
title/abstract/metadata, not the full text; **[K]** background knowledge, not checked against a source in
this run. No paper was read in full for this report, so no claim here is a full-text finding. Every cited
paper has an arXiv id that appeared in the harvested metadata or in an arXiv API response during this run.

## 1. How the corpus was built

```bash
eidothea harvest-arxiv-queries --set uq_whitebox --from 2016-01 --to 2026-12 --per-query 500 \
    --out data/uq_whitebox/harvest                                   # 42 queries, relevance-ranked
eidothea harvest-arxiv-queries --out data/uq_whitebox/harvest \
    --ids 1505.05424 1506.02142 1612.01474 ...                       # 15 landmark ids (seed)
eidothea analyze-sweep data/uq_whitebox/harvest/records.jsonl.gz --out data/uq_whitebox/sweep \
    --since 2015-01-01 --taxonomy uq_whitebox --primary cs.LG
eidothea fetch-citations data/uq_whitebox/sweep/catalog.tsv.gz --out data/uq_whitebox/cites --primary ''
eidothea graph build data/uq_whitebox/sweep/catalog.tsv.gz --taxonomy uq_whitebox \
    --citations data/uq_whitebox/citations_all.tsv --out data/uq_whitebox/graph.json.gz
```

- **Queries:** the `uq_whitebox` probe set (`src/eidothea/probes/sets/uq_whitebox.py`): 17 for topic A, 19 for
  topic B (including three for LLM+PDDL planning, LLM orchestration of skills and LLM-written controller code),
  6 bridge queries (conformal x assurance/verification, uncertainty x runtime assurance, probabilistic
  verification, conformal x interpretable models, OOD x runtime monitors, statistical verification). Each
  query was limited to submissions 2016-01 to 2026-12 and capped at the 500 most relevant results [S].
- **Size:** 11,671 unique papers (11,656 from queries, 15 seeds; two seeds are from 2015) [S]. arXiv
  reported 22,702 hits across the 42 queries; 12,770 were kept under the cap (before de-duplication) and 15
  of 42 queries hit the cap, so the large subfields (conformal, OOD, calibration, BNNs, LLM UQ, symbolic regression, mechanistic
  interpretability, certified robustness, safety filters) are samples, not censuses [S].
- **Tagging:** the `uq_whitebox` taxonomy (30 subfields: 16 in group A, 14 in group B) re-tags every paper
  from title and abstract, independently of which query found it. 8,681 papers carry at least one tag;
  2,990 (25.6%) carry none, mostly off-topic hits of broad queries (e.g. "VIPER" is also a person
  re-identification dataset) [S]. Regexes favour recall; three rounds of spot checks removed the worst false
  positives (the VIPER and Rasp-et-al. collisions, "prior network" in segmentation, the SWAG dataset,
  "conformal" in physics) [S].
- **Citations:** Semantic Scholar citation counts for 11,611 papers (fetched 2026-12-08, unauthenticated, with
  many 429 back-offs) [S]. Counts are used for ranking, with the usual caveat that 2025-2026 papers have had
  little time to be cited. Reference lists (citation *edges*) for the 615 most cited papers were requested
  for a PageRank ranking (section 7).

**Sampling bias to keep in mind.** Relevance ranking with a cap favours recent, keyword-dense abstracts, and
arXiv volume grows every year, so the per-year counts below overstate growth. Use them to compare subfields
within a year, not to measure the growth of the field.

## 2. Counts

### Per year [S]

| Year | Papers | Group A (uncertainty) | Group B (white box) | Both A and B |
|---|---|---|---|---|
| 2016 | 117 | 16 | 21 | 0 |
| 2017 | 160 | 41 | 40 | 4 |
| 2018 | 252 | 84 | 54 | 3 |
| 2019 | 320 | 143 | 88 | 12 |
| 2020 | 475 | 220 | 126 | 18 |
| 2021 | 625 | 339 | 152 | 33 |
| 2022 | 722 | 374 | 190 | 35 |
| 2023 | 999 | 543 | 261 | 55 |
| 2024 | 1,624 | 787 | 572 | 87 |
| 2025 | 2,568 | 1,138 | 1,104 | 181 |
| 2026 | 3,807 | 1,591 | 1,461 | 238 |
| **Total** (incl. 2 from 2015) | **11,671** | **5,278** | **4,069** | **666** |

### Per subfield [S]

Columns are paper counts by first-submission year. A paper can carry several tags.

| Group | Subfield | All | 2016-19 | 2020-22 | 2023-24 | 2025-26 |
|---|---|---|---|---|---|---|
| A | Uncertainty quantification (general, epistemic/aleatoric) | 1,861 | 88 | 291 | 466 | 1,016 |
| A | Bayesian neural networks and variational inference | 654 | 136 | 229 | 156 | 133 |
| A | MC dropout | 514 | 46 | 163 | 102 | 203 |
| A | Deep ensembles and ensemble disagreement | 542 | 20 | 154 | 150 | 218 |
| A | Laplace approximation and SWAG | 113 | 6 | 27 | 34 | 46 |
| A | Evidential deep learning and prior networks | 200 | 7 | 26 | 70 | 97 |
| A | Distance-aware single-pass models (SNGP, DUQ, DDU) | 89 | 4 | 25 | 16 | 44 |
| A | Calibration (temperature scaling, ECE) | 834 | 22 | 103 | 156 | 553 |
| A | Conformal prediction (split, full, CQR) | 920 | 26 | 67 | 239 | 588 |
| A | Adaptive/online conformal and conformal risk control | 395 | 1 | 20 | 66 | 308 |
| A | Conformal prediction for control, planning and RL | 339 | 1 | 9 | 68 | 261 |
| A | Out-of-distribution, anomaly and novelty detection | 933 | 28 | 210 | 296 | 399 |
| A | Uncertainty in LLMs (semantic entropy, verbalized confidence) | 544 | 0 | 6 | 131 | 407 |
| A | Uncertainty-aware control, planning and MPC | 99 | 9 | 17 | 22 | 51 |
| A | Uncertainty in RL (critic ensembles, pessimism, exploration) | 417 | 27 | 73 | 101 | 216 |
| A | Safe RL and safety filters (CBF, HJ reachability) | 694 | 20 | 123 | 180 | 371 |
| B | Interpretability and explainability (general) | 1,660 | 21 | 115 | 294 | 1,230 |
| B | Distilling networks into trees and rules | 91 | 12 | 28 | 16 | 35 |
| B | Programmatic policies and programmatic RL | 32 | 4 | 4 | 12 | 12 |
| B | Neurosymbolic methods and program synthesis | 222 | 17 | 34 | 51 | 120 |
| B | LLM-written policies and controllers as code | 118 | 0 | 1 | 24 | 93 |
| B | Generalist model writes or orchestrates explicit plans (LLM+PDDL, skills) | 220 | 0 | 1 | 59 | 160 |
| B | Symbolic regression and equation discovery (PySR, AI Feynman, KANs) | 996 | 35 | 88 | 271 | 602 |
| B | Mechanistic interpretability (circuits, SAEs) | 966 | 12 | 10 | 118 | 826 |
| B | Compiling transformers to and from code (RASP, Tracr) | 38 | 2 | 2 | 12 | 22 |
| B | Complete NN verification (SMT/MILP: Reluplex, Marabou) | 260 | 24 | 71 | 68 | 97 |
| B | Bound propagation, abstract interpretation, certified robustness | 492 | 79 | 128 | 91 | 194 |
| B | Closed-loop verification and reachability of NN controllers | 82 | 4 | 31 | 25 | 22 |
| B | Runtime assurance, simplex architectures and shielding | 316 | 14 | 50 | 65 | 187 |
| B | Certified or verified extraction of policies | 18 | 1 | 4 | 2 | 11 |

What the counts say, with the sampling caveat above [S]:

- Within topic A the mass has moved from weight-space Bayesian methods (BNN/VI is the only subfield whose
  2025-26 count is below its 2020-22 count) to **distribution-free and post-hoc methods**: conformal
  (588 in 2025-26), calibration (553), and LLM confidence (407, from 6 in 2020-22).
- **Conformal for control and planning** went from 10 papers before 2023 to 261 in 2025-26, and adaptive or
  online conformal from 21 to 308: the uncertainty tool that safety-minded control people use is now
  conformal, not Bayesian.
- Within topic B, **mechanistic interpretability** (826 in 2025-26) and symbolic regression/KANs (602) dominate;
  the subfields that produce *checkable artefacts for control* are small: distillation into trees/rules 91,
  programmatic policies 32, certified extraction 18, closed-loop NN verification 82.
- **LLM-written code and LLM-orchestrated plans** are new (1 paper each before 2023, 93 and 160 in 2025-26).
- Louvain clustering of the topic graph puts **safe RL and safety filters in the same community as
  verification, runtime assurance and programmatic policies**, not with the uncertainty methods; conformal
  forms its own community. The communities are: (1) Bayesian/ensemble/calibration/OOD/LLM UQ, (2) safety
  filters, shields, runtime assurance, verification, trees, programs, LLM code and plans, (3) interpretability,
  mechanistic interpretability, symbolic regression, transformer compilation, (4) the three conformal topics.

## 3. The papers that matter most for a safety layer

Selection: the most cited paper(s) of each subfield that a safety layer can use, plus the founding paper of
each mechanism. Citations are Semantic Scholar counts on 2026-12-08 [S] ("new" = too recent to have a count).
"Mechanism" and the first half of each "safety layer" line are [M] from the abstract; the failure modes are
[K] unless the abstract states them.

### A. Uncertainty

| # | arXiv | Paper | Cites | Mechanism | What it gives a safety layer / failure mode |
|---|---|---|---|---|---|
| 1 | 1505.05424 | Weight Uncertainty in Neural Networks (Bayes by Backprop) | 2,401 | A distribution over weights learned by minimising a variational free energy [M]. | Epistemic uncertainty from one model. Fails: mean-field posteriors are often over-confident off the data and costly at inference [K]. |
| 2 | 1506.02142 | Dropout as a Bayesian Approximation | 14,109 | Dropout training cast as approximate Bayesian inference; test-time dropout samples give model uncertainty [M]. | A cheap score from any dropout network. Fails: the score depends on the dropout rate, not only on the data; poorly calibrated under shift [K]. |
| 3 | 1612.01474 | Simple and Scalable Predictive Uncertainty Estimation using Deep Ensembles | 9,640 | Several independently trained networks; their disagreement is the uncertainty [M]. | The default model-free disagreement score for continuous commands. Fails: costs N networks; members can agree confidently on the same wrong extrapolation [K]. |
| 4 | 1703.04977 | What Uncertainties Do We Need in Bayesian Deep Learning for Computer Vision? | 7,385 | Separates aleatoric (noise) from epistemic (model) uncertainty [M]. | Tells a gate which uncertainty to gate on: epistemic means "do not act, I have not seen this". Fails: the split is only as good as the posterior approximation [K]. |
| 5 | 1706.04599 | On Calibration of Modern Neural Networks | 12,184 | Shows modern networks are poorly calibrated; temperature scaling fixes much of it [M]. | Softmax confidence cannot be used raw; calibrate first. Fails: calibration on one distribution does not transfer to a shifted one [K]. |
| 6 | 1902.02476 | A Simple Baseline for Bayesian Uncertainty in Deep Learning (SWAG) | 1,085 | A Gaussian fitted to SGD iterates around the SWA solution [M]. | A posterior from a standard training run. Fails: local (one mode) [K]. |
| 7 | 2106.14806 | Laplace Redux | 558 | Laplace approximation around a trained network, made practical [M]. | Post-hoc uncertainty for an existing network without retraining. Fails: local Gaussian, sensitive to the Hessian approximation [K]. |
| 8 | 1806.01768 | Evidential Deep Learning to Quantify Classification Uncertainty | 1,981 | The network outputs Dirichlet evidence, giving uncertainty in one pass [M]. | Single-pass score. Fails: evidential scores have been criticised as not reflecting epistemic uncertainty reliably [K]. |
| 9 | 2006.10108 | Simple and Principled Uncertainty Estimation via Distance Awareness (SNGP) | 629 | Spectral normalisation plus a Gaussian-process output layer make a single network distance-aware [M]. | Cheap OOD-aware score on embedded hardware. Fails: needs architectural changes; distance in feature space is not distance in physical risk [K]. |
| 10 | 2107.07511 | A Gentle Introduction to Conformal Prediction | 1,544 | Distribution-free prediction sets with finite-sample coverage around any model [M]. | The guarantee a gate can state: `P(covered) >= 1 - alpha`. Fails: marginal, not conditional; needs exchangeability [M]/[K]. |
| 11 | 1905.03222 | Conformalized Quantile Regression | 1,482 | Conformal intervals adaptive to heteroscedasticity [M]. | Intervals that are tight where the model is good. Fails: same exchangeability assumption [K]. |
| 12 | 1904.06019 | Conformal Prediction Under Covariate Shift | 1,082 | Weighted conformal valid under a known or estimated likelihood ratio [M]. | A route to coverage under a known shift. Fails: the likelihood ratio must be estimated accurately [M]. |
| 13 | 2106.00170 | Adaptive Conformal Inference Under Distribution Shift | 888 | Online threshold updates that track an arbitrary drifting distribution [M]. | A threshold that follows drift. Fails: long-run average coverage only; feedback must be honest (a safety layer should only let it tighten) [K]. |
| 14 | 2202.13415 | Conformal Prediction Beyond Exchangeability | 836 | Coverage bounds when exchangeability is violated, e.g. drift [M]. | Quantifies how much coverage is lost under drift. Fails: bounds can be loose [K]. |
| 15 | 2208.02814 | Conformal Risk Control | 568 | Controls the expected value of any monotone loss, generalising split conformal [M]. | Gate on expected cost (collision, spill) instead of miscoverage. Fails: monotone losses only; expectation, not worst case [M]/[K]. |
| 16 | 2110.01052 | Learn then Test | 476 | Calibrates any model to satisfy explicit finite-sample risk guarantees via multiple testing [M]. | Choosing thresholds for several risks at once. Fails: guarantees are on the calibration distribution [K]. |
| 17 | 1610.02136 | A Baseline for Detecting Misclassified and Out-of-Distribution Examples | 5,107 | Maximum softmax probability as an OOD and error detector [M]. | The baseline every OOD monitor must beat. Fails: confident errors are invisible to it [K]. |
| 18 | 2302.09664 | Semantic Uncertainty (semantic entropy) | 1,143 | Entropy over meaning clusters of sampled generations [M]. | A score for LLM-proposed plans. Fails: needs many samples (slow); meaning clustering can itself err [K]. |
| 19 | 2305.14975 | Just Ask for Calibration | 1,190 | Verbalised confidence from RLHF-tuned LLMs can be better calibrated than token probabilities [M]. | A cheap black-box score for API models. Fails: self-reports can be manipulated by the prompt [K]. |
| 20 | 2307.01928 | Robots That Ask For Help (KnowNo) | 570 | Conformal prediction over an LLM planner's options; ask for help when the set is not a singleton [M]. | The "defer to a human" rule with a task-completion guarantee. Fails: the guarantee covers the option set the LLM offered, not options it never proposed [K]. |
| 21 | 1805.12114 | Deep RL in a Handful of Trials using Probabilistic Dynamics Models (PETS) | 1,818 | Ensembles of probabilistic dynamics models inside MPC [M]. | Uncertainty-aware model-based control. Fails: no safety guarantee by itself [K]. |
| 22 | 1812.05506 | A Predictive Safety Filter for Learning-Based Control | 454 | A filter that modifies an RL input only when needed to satisfy state and input constraints [M]. | The safety-filter pattern a layer can host. Fails: needs a model and a feasible backup [K]. |
| 23 | 2210.10254 | Safe Planning in Dynamic Environments using Conformal Prediction | 306 | MPC with conformal regions around trajectory predictions of other agents [M]. | A probabilistic safety guarantee for planning around predicted agents. Fails: guarantee at a user-chosen probability, under exchangeable trajectories [M]. |

### B. White box

| # | arXiv | Paper | Cites | Mechanism | What it gives a safety layer / failure mode |
|---|---|---|---|---|---|
| 24 | 1805.08328 | Verifiable RL via Policy Extraction (VIPER) | 457 | Imitation with a DNN oracle and its Q-function trains decision-tree policies that are verified [M]. | A finite tree a layer can check exhaustively; reported equal performance on Pong/cart-pole [M]. Fails: fidelity drops on high-dimensional inputs [K]. |
| 25 | 1804.02477 | Programmatically Interpretable RL (PIRL) | 456 | Policies in a domain-specific language, found by search guided by a neural policy [M]. | Policies as short programs, interpretable and verifiable. Fails: the DSL limits what can be expressed [K]. |
| 26 | 2209.07753 | Code as Policies | 2,552 | An LLM writes robot policy code that composes perception and control-primitive APIs [M]. | Puts the generalist's output in a form that can be inspected before it runs. Fails: generated code fails silently (see 2612.02930) [M]. |
| 27 | 2304.11477 | LLM+P | 767 | LLM translates the task to PDDL; a classical planner finds a correct/optimal plan [M]. | The orchestrator split: the plan comes from a sound planner. Fails: a wrong PDDL translation yields a correct plan for the wrong problem [K]. |
| 28 | 1905.11481 | AI Feynman | 1,539 | Recursive symbolic regression exploiting symmetries and separability [M]. | Closed-form models of dynamics that can be audited. Fails: scales to few variables [K]. |
| 29 | 2404.19756 | KAN: Kolmogorov-Arnold Networks | 2,512 | Learnable univariate spline activations on edges instead of weights [M]. | Networks that can be simplified into formulas. Fails: symbolic extraction is not guaranteed faithful [K]. |
| 30 | 2309.08600 | Sparse Autoencoders Find Highly Interpretable Features | 1,923 | Sparse dictionaries over activations recover monosemantic features [M]. | Possible internal monitors (a "this feature is active" signal). Fails: no completeness or safety guarantee [K]. |
| 31 | 2301.05062 | Tracr: Compiled Transformers | 150 | Compiles RASP programs into transformer weights with known structure [M]. | Ground truth for checking interpretability tools; the reverse of white-boxing. Fails: compiled models are not trained models [K]. |
| 32 | 1702.01135 | Reluplex | 2,277 | SMT solving extended to ReLU networks to verify properties or find counterexamples [M]. | Sound and complete checks of small networks. Fails: exponential worst case [K]. |
| 33 | 1811.00866 | Efficient NN Robustness Certification with General Activations (CROWN) | 1,022 | Linear bound propagation through general activations [M]. | Fast sound bounds on network outputs. Fails: bounds loosen with depth and input range [K]. |
| 34 | 2103.06624 | Beta-CROWN | 391 | Bound propagation with per-neuron split constraints inside branch-and-bound [M]. | Complete verification at scale (the alpha-beta-CROWN line). Fails: still local properties [K]. |
| 35 | 2004.05519 | NNV | 314 | Set-based reachability for DNNs and learning-enabled CPS [M]. | Closed-loop reachability of NN controllers. Fails: over-approximation grows over long horizons [K]. |
| 36 | 1708.08611 | Safe RL via Shielding | 1,303 | A shield synthesised from a temporal-logic spec corrects unsafe actions [M]. | The shield pattern: a verified component overrides a learner. Fails: needs an abstraction of the dynamics [K]. |
| 37 | 2102.12981 | The Black-Box Simplex Architecture | 38 | Runtime checks replace static verification of the baseline controller [M]. | The switch rule a layer can own; F-16 and multi-robot case studies [M]. Fails: the runtime check needs a model to look ahead [K]. |
| 38 | 1908.00528 | Neural Simplex Architecture | 98 | Simplex for neural controllers, including switching control back to the learned controller [M]. | Return-to-learner logic. Fails: chattering without a dwell [K]. |
| 39 | 2110.03506 | Run Time Assurance for Safety-Critical Systems (introduction) | 136 | Survey of RTA as online filters on an unverified primary controller [M]. | Vocabulary and design space for the switch. Fails: survey, no new guarantee [K]. |

## 4. Topic B in detail: a generalist writes or orchestrates explicit code or plans

This subsection answers a specific question from the user's input (the YC Paper Club "Robotics Hype vs.
Reality", Dec 2026, segment "Bridging Generalization and Speed": LLM agents as orchestrators guiding
specialised policies such as PDDL planners, VLAs and learned neural policies, because direct LLM execution is
too slow for real-time control).

- **Code as the interface.** Code as Policies 2209.07753 [M] is the anchor (2,552 citations [S]). A 2026
  wave of follow-ups is in the corpus (e.g. CaP-X benchmark 2603.22435, 260 citations [S]). Reliability
  evidence: RoboInspector 2508.21378 [M] finds policy code unreliable across instruction variants; the
  open-weight audit 2612.02930 [M] reruns a code-as-policy benchmark with 21 open models and finds that
  larger models fail less but nearly always *silently* (the program completes while moving the arm wrongly),
  that 17 bugs in its own pipeline produced plausible scores, and that success drops from 26.5% to 2.8% when
  the privileged simulator API is replaced by a sensor-only API. A neuro-symbolic variant adds explicit
  symbolic verification to code-as-policies 2510.21302 [M].
- **Plans through a sound planner.** LLM+P 2304.11477 [M]; Code-as-Symbolic-Planner 2503.01700 [M]; a
  constraint-enforcing planner-executor for PX4 drones that keeps the LLM out of the control loop and reports
  fewer LLM calls than tightly coupled control, PEACE 2606.00104 [M]; an LMM planner selecting 3D skill
  policies, LMM-3DP 2501.18733 [M].
- **Uncertainty at the plan level.** KnowNo 2307.01928 [M]; S-ATLAS, distributed LLM multi-robot planning
  with user-defined mission success rates via conformal prediction 2402.15368 [M]; HERACLEs, LTL plans with
  natural-language predicates and conformal LLM choices 2309.10092 [M]; introspective planning 2402.06529 [M].
- **RAGs and REX** (the systems presented in the talk, an LLM that generates robot control code with about
  78% reported success, and a variant with continuous memory) were searched for on arXiv by title, abstract
  phrase ("Robot Agent Generation"), and author with code/robot terms; no matching paper was found, so they
  are not cited and their numbers are not checked here. Two nearby 2026 papers seen in the API responses, not
  claimed to be RAGs: "Agentic Robot Creation through Generation, Verification, and Revision" 2610.17881 and
  "EmbodiedSWE: Coding Agents for Long Horizon Dexterous Robotics" 2609.27308 [M, titles only].

What this means for a safety layer: the generalist's *output format* is the lever. Free-form code fails
silently and cannot be enumerated; a plan in a closed format (PDDL actions, a step list over declared
actions, a tree) can be checked before it runs and rechecked while it runs.

## 5. Bridges: uncertainty combined with white-box or verified methods

`graph.group_bridges(g, "A uncertainty", "B white box")` returns 666 papers tagged in both groups [S].
Dropping the two generic tags (general UQ, general interpretability) leaves 302 [S]; restricting to papers
that pair a *specific* uncertainty method (conformal, ensembles, dropout, BNN, Laplace, evidential,
distance-aware, calibration, OOD, LLM UQ, UQ in control/RL) with a *checkable* artefact (runtime assurance or
shield, complete/bound/closed-loop verification, certified extraction, trees, programmatic policies, LLM code
or plans) leaves **106**, of which 61 are from 2025-26 and only 15 from before 2023 [S]. The most frequent
specific pairings: safety filter x runtime assurance/shield 101, OOD x runtime monitor/shield 30, conformal x
runtime assurance/shield 19 (+18 conformal-for-control x shield), safety filter x complete verification 16,
LLM UQ x LLM plans 10 [S].

The bridges, by the role they could play [M unless marked]:

| Pattern | Papers | What it does |
|---|---|---|
| **Conformal shield / gate** | 2612.10763 Online Conformal Shielding; 2506.11033 Adaptive Shielding under hidden-parameter shifts | A pre-execution shield executes or intervenes on proposed actions, with a threshold updated online from partial safety feedback; reports selective safety risk near target under coupled shifts where fixed shields exceed it, executing >95% of steps on ManiSkill (2612.10763). |
| **Uncertainty-gated runtime assurance** | 2406.02436 SODA-MPC; 2309.08603 fallback-safe MPC; 2310.05921 Conformal Decision Theory; 2605.24463 cost-aware ACI for RTA | A conformalised ensemble flags OOD predictions and triggers a reachability-based fallback (2406.02436); decisions such as "trust nominal policy vs. switch to backup" with statistical risk guarantees (2310.05921). |
| **Statistics licensing delayed fallback** | 2606.25371 Conformal recovery-deadline certificates | A split-conformal bound on an adapting controller's recovery time licenses delayed fallback, backed by a verified hard limit; argues a latching simplex rule suppresses capable adapting controllers; marginal, weighted (shift) and Mondrian coverage. |
| **Verified bounds with probabilistic guarantees** | 2312.08604 neural reachable tubes via scenario optimisation + conformal; 2503.17395 CP-NCBF; 2602.03799 conformal reachability | Conformal prediction certifies learned safety artefacts (reachable tubes, neural CBFs) with a user-chosen error rate instead of a Lipschitz-based proof. |
| **Verifying probabilistic networks** | 2102.09479 verifying probabilistic specifications (BNNs, MC dropout); 2306.13614 / 2306.10742 certification of BNNs; 2405.18942 verifiably robust conformal prediction | Formal verification extended to stochastic networks or to conformal sets under attack. |
| **Predictive runtime verification** | 2311.09482 robust conformal STL runtime verification under shift; 2504.13478 safety monitoring in OOD scenarios | Predict violations of temporal-logic specs with conformal guarantees that survive bounded shift (2311.09482) or come from adaptive conformal (2504.13478, which also argues OOD detection alone is not safety monitoring). |
| **Programmatic shields** | 2410.05641 Aegis | Synthesises lightweight programmatic runtime shields for neural policies (CEGIS + Bayesian optimisation); reports correcting all unsafe commands with fewer interventions than the prior state of the art. Not uncertainty-based, but the white-box half of a gate. |
| **Uncertainty over generated plans** | 2307.01928, 2402.15368, 2309.10092 | Conformal sets over LLM planner options; ask for help when unsure. |

## 6. Open gaps

1. **No end-to-end combination** in the harvest of (a) a policy distilled into checkable code, (b) the
   network gated by calibrated uncertainty, and (c) a simplex switch between them, owned by an external
   layer. The pieces exist separately (VIPER 1805.08328; conformal shields 2612.10763; Black-Box Simplex
   2102.12981) [S/M].
2. **Conditional coverage in rare, dangerous states** remains open. Marginal guarantees dominate; Mondrian
   (group) coverage appears only where groups are named in advance (2606.25371) [M].
3. **Who supplies the score.** In every bridge paper the uncertainty comes from the same system that
   proposes the action. Binding the score to the command, signing it, and keeping its calibration as
   evidence with an expiry date are engineering problems the literature does not address [K].
4. **Generated code is evaluated by success rate**, which hides silent failures (2612.02930) [M]. There is
   little work on static safety checking of LLM-generated robot plans against an external spec; the closest
   are neuro-symbolic verification inside the generator (2510.21302) and constraint layers (2606.00104) [M].
5. **Certified extraction is tiny** (18 papers by the tag) [S], and most distillation work targets
   classification or games, not continuous control with physical constraints [K].
6. **Calibration under shift for control** is addressed by adaptive/online conformal (2106.00170,
   2612.10763), but those methods need feedback about violations, which in a physical system means near-misses
   or failures; tighten-only adaptation is a design choice that the literature does not make explicit [K].

## 7. Graph, ranking and reproducibility

- Graph: 11,701 nodes (11,671 papers, 30 topics), 14,659 tagging edges [S]. With citation counts only,
  `graph report` ranks by count; the most cited papers in the corpus are Dropout as a Bayesian
  Approximation (1506.02142), On Calibration (1706.04599), Deep Ensembles (1612.01474) and What Uncertainties
  (1703.04977), then a multi-agent actor-critic paper that entered through an RL query (1706.02275, off
  topic) and the misclassification/OOD baseline (1610.02136) [S].
- Citation edges: `fetch-references` for the 615 most cited tagged papers (plus seeds) returned 20,501
  arXiv-to-arXiv reference edges (17,131 references without an arXiv id skipped); 3,851 of them land inside
  the corpus [S]. PageRank over those edges ranks Bayes by Backprop (1505.05424), Dropout as a Bayesian
  Approximation (1506.02142), the OOD baseline (1610.02136), Reluplex (1702.01135), Deep Ensembles
  (1612.01474) and On Calibration (1706.04599) highest; the first white-box-for-control paper is Code as
  Policies (2209.07753, 12th) and the first safe-RL paper Safe Model-based RL with Stability Guarantees
  (1705.08551, 13th) [S]. Only the most cited 615 papers have outgoing edges, so this ranks foundations, not
  recent work.
- Citation flow between the groups is thin: counting each citing-topic/cited-topic pair, A cites A 11,270
  times and B cites B 2,256 times, but A cites B only 471 times and B cites A 501 times (about 7% of pairs)
  [S]. Among the 666 bridge papers the highest PageRank goes to Safe RL via Shielding (1708.08611), KnowNo
  (2307.01928), conformal prediction beyond exchangeability (2202.13415) and robust model predictive shielding
  (1910.10885) [S].
- Reproduce: the commands in section 1 (network needed for harvest and citations). Data stays under
  `data/` (git-ignored). Code added for this run: `eidothea harvest-arxiv-queries`
  (`src/eidothea/probes/harvest_queries.py`), the `uq_whitebox` taxonomy and probe set, and
  `graph.group_bridges`, with offline tests.
