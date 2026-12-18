"""Uncertainty quantification and black-box-to-white-box methods for neural networks.

Queries for ``eidothea harvest-arxiv-queries --set uq_whitebox``, which builds a relevance-capped corpus
(the large subfields have tens of thousands of papers), then ``analyze-sweep --taxonomy uq_whitebox``
re-tags every paper on its own, independently of which query found it. Prefixes:

* ``a_``  uncertainty: Bayesian networks, ensembles, distance-aware models, calibration, conformal
  prediction, OOD detection, LLM confidence, and their use in MPC, safe RL and safety filters;
* ``b_``  white box: distillation into trees and programs, LLM-written code and plans, symbolic
  regression, mechanistic interpretability, formal verification, runtime assurance and shields;
* ``x_``  bridges: uncertainty combined with white-box or verified methods.

The landscape built from it is ``docs/landscapes/UNCERTAINTY_AND_WHITE_BOX.md``.
"""

PROBES: dict[str, str] = {
    # --- A. uncertainty
    "a_bnn": 'abs:"bayesian neural network*" OR abs:"bayes by backprop" OR abs:"bayesian deep learning"',
    "a_mc_dropout": 'abs:"MC dropout" OR abs:"Monte Carlo dropout" OR abs:"dropout as a Bayesian"',
    "a_ensembles": 'abs:"deep ensemble*" OR abs:"ensemble disagreement"',
    "a_laplace_swag": '(abs:"Laplace approximation" AND (abs:"neural network*" OR abs:"deep learning")) OR abs:SWAG OR abs:"stochastic weight averaging"',
    "a_evidential": 'abs:"evidential deep learning" OR abs:"evidential regression" OR abs:"prior network*" OR abs:"posterior network"',
    "a_distance_aware": 'abs:SNGP OR abs:"deterministic uncertainty" OR abs:"distance-aware" OR abs:"spectral-normalized neural Gaussian"',
    "a_calibration": 'abs:"temperature scaling" OR abs:"expected calibration error" OR (abs:miscalibrat* AND abs:"neural network*")',
    "a_conformal": 'abs:"conformal prediction"',
    "a_conformal_adaptive": 'abs:"conformal risk control" OR abs:"adaptive conformal" OR abs:"online conformal" OR (abs:conformal AND abs:"distribution shift")',
    "a_conformal_control": 'abs:conformal AND (abs:control OR abs:robot* OR abs:"reinforcement learning" OR abs:planning OR abs:"model predictive")',
    "a_ood": 'abs:"out-of-distribution detection" OR abs:"OOD detection"',
    "a_llm_uq": 'abs:"semantic entropy" OR abs:"verbalized confidence" OR ((abs:"uncertainty quantification" OR abs:"uncertainty estimation" OR abs:"confidence estimation") AND (abs:LLM OR abs:LLMs OR abs:"large language model*"))',
    "a_uq_mpc": '(abs:uncertainty OR abs:ensemble*) AND (abs:"model predictive control" OR abs:MPC) AND (abs:learned OR abs:"neural network*")',
    "a_critic_ensembles": '(abs:ensemble OR abs:ensembles) AND (abs:critic OR abs:critics OR abs:"Q-functions") AND abs:"reinforcement learning"',
    "a_uq_robot": 'abs:"uncertainty-aware" AND (abs:robot* OR abs:"reinforcement learning")',
    "a_safety_filter": '(abs:"safety filter*" OR abs:"control barrier function*") AND (abs:learn* OR abs:"neural network*")',
    "a_safe_rl_uq": 'abs:"safe reinforcement learning" AND (abs:uncertainty OR abs:probabilistic OR abs:Bayesian)',
    # --- B. white box
    "b_tree_distill": 'abs:"decision tree*" AND (abs:distill* OR abs:extract*) AND (abs:"neural network*" OR abs:policy OR abs:policies OR abs:"deep")',
    "b_programmatic": 'abs:VIPER OR abs:"programmatic reinforcement learning" OR abs:"programmatic polic*" OR abs:"programmatically interpretable"',
    "b_program_synthesis": 'abs:"program synthesis" AND (abs:policy OR abs:policies OR abs:neurosymbolic OR abs:"neuro-symbolic" OR abs:controller)',
    "b_code_policy": 'abs:"code as policies" OR ((abs:LLM OR abs:"language model*") AND abs:code AND abs:robot* AND (abs:policy OR abs:policies OR abs:controller))',
    "b_llm_pddl": '(abs:LLM OR abs:LLMs OR abs:"large language model*") AND (abs:PDDL OR abs:"classical planner*" OR abs:"symbolic planner*")',
    "b_llm_orchestrate": '(abs:LLM OR abs:"large language model" OR abs:VLM) AND (abs:robot OR abs:robots OR abs:robotic) AND (abs:orchestrator OR abs:orchestrate OR abs:"skill library" OR abs:"primitive skills" OR abs:"low-level policy" OR abs:"low-level policies" OR abs:"low-level controller")',
    "b_llm_controller_code": '(abs:LLM OR abs:"large language model*") AND (abs:"controller code" OR abs:"control code" OR abs:"robot code" OR abs:"code generation") AND (abs:robot* OR abs:control)',
    "b_symreg": 'abs:"symbolic regression" OR abs:"AI Feynman"',
    "b_kan": 'abs:"Kolmogorov-Arnold network*"',
    "b_mech_interp": 'abs:"mechanistic interpretability" OR abs:"circuit discovery" OR abs:"activation patching"',
    "b_sae": 'abs:"sparse autoencoder*" AND (abs:interpretab* OR abs:monosemantic* OR abs:features)',
    "b_rasp": 'abs:RASP OR abs:Tracr OR abs:"transformer programs" OR abs:"thinking like transformers"',
    "b_verif_complete": 'abs:Reluplex OR abs:Marabou OR abs:"neural network verification" OR abs:"verification of neural networks"',
    "b_verif_bound": 'abs:CROWN OR abs:"bound propagation" OR (abs:"abstract interpretation" AND abs:neural)',
    "b_closed_loop": 'abs:reachability AND (abs:"neural network control*" OR abs:"neural feedback" OR abs:"learned controller*")',
    "b_rta": 'abs:"simplex architecture" OR abs:"runtime assurance" OR abs:"run-time assurance" OR abs:"black-box simplex"',
    "b_shield": 'abs:shield* AND abs:"reinforcement learning" AND abs:safe*',
    "b_cert_extract": '(abs:extract* OR abs:distill*) AND (abs:verif* OR abs:certif*) AND (abs:policy OR abs:policies OR abs:controller*)',
    "b_rule_extract": 'abs:"rule extraction" AND abs:"neural network*"',
    # --- bridges (uncertainty x white box / verified)
    "x_conformal_assurance": 'abs:conformal AND (abs:shield* OR abs:"runtime assurance" OR abs:"runtime monitor*" OR abs:"safety filter" OR abs:verif* OR abs:certif*)',
    "x_uq_rta": 'abs:uncertainty AND (abs:"runtime assurance" OR abs:simplex OR abs:"runtime monitor*" OR abs:"safety monitor*" OR abs:shield*)',
    "x_verif_probabilistic": '(abs:"neural network verification" OR abs:"formal verification" OR abs:"bound propagation") AND (abs:"Bayesian neural" OR abs:"probabilistic guarantee*" OR abs:"uncertainty")',
    "x_conformal_interp": 'abs:conformal AND (abs:"symbolic regression" OR abs:"decision tree*" OR abs:interpretab* OR abs:"program synthesis")',
    "x_ood_monitor": 'abs:"out-of-distribution" AND (abs:"runtime monitor*" OR abs:"safety monitor*" OR abs:"runtime verification")',
    "x_statistical_verif": '(abs:"statistical verification" OR abs:"statistical model checking" OR abs:"probabilistic verification") AND (abs:"neural network*" OR abs:"learned controller*" OR abs:"learning-enabled")',
}

GROUPS: dict[str, tuple[str, ...]] = {
    'uncertainty': (
        'a_bnn',
        'a_mc_dropout',
        'a_ensembles',
        'a_laplace_swag',
        'a_evidential',
        'a_distance_aware',
        'a_calibration',
        'a_conformal',
        'a_conformal_adaptive',
        'a_conformal_control',
        'a_ood',
        'a_llm_uq',
        'a_uq_mpc',
        'a_critic_ensembles',
        'a_uq_robot',
        'a_safety_filter',
        'a_safe_rl_uq',
    ),
    'white box': (
        'b_tree_distill',
        'b_programmatic',
        'b_program_synthesis',
        'b_code_policy',
        'b_llm_pddl',
        'b_llm_orchestrate',
        'b_llm_controller_code',
        'b_symreg',
        'b_kan',
        'b_mech_interp',
        'b_sae',
        'b_rasp',
        'b_verif_complete',
        'b_verif_bound',
        'b_closed_loop',
        'b_rta',
        'b_shield',
        'b_cert_extract',
        'b_rule_extract',
    ),
    'bridges (uncertainty x white box / verified)': (
        'x_conformal_assurance',
        'x_uq_rta',
        'x_verif_probabilistic',
        'x_conformal_interp',
        'x_ood_monitor',
        'x_statistical_verif',
    ),
}
