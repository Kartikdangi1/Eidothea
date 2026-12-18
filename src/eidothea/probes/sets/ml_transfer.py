"""Machine-learning ideas that could transfer to robot policies, plus open problems in robot learning.

Topic probes for ``eidothea scan-arxiv-topics --set ml_transfer``: per half-year counts and the most
relevant papers of each probe. The first group follows techniques from language models and general
ML (test-time scaling, few-step generation, RL for generative models, quantization, off-policy
scaling); the second follows gaps specific to robot learning (benchmarks, task decomposition,
intervention, latency, edge inference, cross-embodiment).
"""

from eidothea.probes.sets.robot_learning import THEMES, TRENDS  # noqa: F401  (same scoring as robot learning)

TRANSFER = {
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
}

GAPS = {
    "perturbation_benchmarks": '(abs:LIBERO OR abs:"manipulation benchmark") AND (abs:perturbation OR abs:robustness OR abs:generalization OR abs:memoriz*)',
    "task_decomposition_vlm": '(abs:"task decomposition" OR abs:"subgoal" OR abs:"skill chaining" OR abs:"skill sequencing") AND (abs:VLM OR abs:LLM OR abs:"language model") AND abs:robot*',
    "learned_trigger_intervention": '(abs:"when to intervene" OR abs:"intervention prediction" OR abs:"failure prediction" OR abs:"failure detection") AND abs:robot*',
    "latency_async_inference": '(abs:asynchronous OR abs:latency OR abs:"inference delay") AND (abs:"action chunk*" OR abs:"robot policy" OR abs:VLA)',
    "cpu_edge_robot_inference": '(abs:"edge device*" OR abs:"on-device" OR abs:CPU OR abs:"Raspberry Pi" OR abs:Jetson) AND (abs:VLA OR abs:"robot policy" OR abs:"diffusion policy")',
    "small_data_rl_robot_sim": '(abs:"sample-efficient" OR abs:"sample efficient") AND (abs:"robot*" AND abs:"reinforcement learning") AND (abs:"demonstration*")',
    "cross_embodiment_sim": '(abs:"cross-embodiment" OR abs:"multi-embodiment") AND (abs:simulation OR abs:procedural OR abs:"morphology")',
}

PROBES: dict[str, str] = {**TRANSFER, **GAPS}
GROUPS: dict[str, tuple[str, ...]] = {
    "transfer from language models and general ML": tuple(TRANSFER),
    "robot-learning gaps": tuple(GAPS),
}
