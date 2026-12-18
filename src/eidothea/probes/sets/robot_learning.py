"""Robot learning for manipulation: generative policies, action chunking, RL from demonstrations and interventions.

Probes for ``eidothea scan-arxiv-recent --set robot_learning`` (every new paper, newest first) or
``scan-arxiv-topics`` (counts and the most relevant papers). They follow flow-matching and diffusion
policies, action chunking for long-horizon RL, offline-to-online RL with demonstrations, the LIBERO
benchmark, vision-language-action models, human-in-the-loop RL, quantized and efficient policies,
training pipelines, pretrained world models, skill chaining, test-time selection, real-world RL,
affordance learning, and neural feature fields (NeRF, Gaussian splatting, descriptor and semantic
fields) as scene representations for robots.
Humanoid robots have their own set (``humanoid``).
"""

# Proceedings and journals ``eidothea build robot_learning`` scans completely (``eidothea venues list``).
VENUES = ("corl-2024", "corl-2023", "rss-2024", "rss-2023", "icra-2025")

PROBES: dict[str, str] = {
    "flow_matching_diffusion_policies_manipulation": '((abs:"flow matching" OR abs:"diffusion policy" OR abs:"rectified flow") AND (abs:"robot" OR abs:"manipulation" OR abs:"robotic") AND (abs:"policy" OR abs:"imitation learning" OR abs:"reinforcement learning"))',
    "action_chunking_qchunking_long_horizon_rl": '((abs:"action chunking" OR abs:"Q-chunking" OR abs:"action chunk") AND (abs:"reinforcement learning" OR abs:"long-horizon" OR abs:"sparse reward"))',
    "offline_online_rl_demo_seeded_sparse_reward": '((abs:"RLPD" OR abs:"offline-to-online" OR abs:"demonstration-guided") AND (abs:"reinforcement learning" OR abs:"sample efficient") AND (abs:"sparse reward" OR abs:"manipulation" OR abs:"robot"))',
    "libero_benchmark_manipulation_methods": '(abs:"LIBERO" AND (abs:"benchmark" OR abs:"manipulation" OR abs:"policy" OR abs:"imitation learning" OR abs:"reinforcement learning"))',
    "vision_language_action_foundation_models": '((abs:"vision-language-action" OR abs:"VLA model" OR abs:"robot foundation model") AND (abs:"manipulation" OR abs:"policy" OR abs:"generalist"))',
    "hil_rl_human_intervention_expert_gated": '((abs:"human-in-the-loop" OR abs:"human intervention" OR abs:"expert intervention") AND (abs:"reinforcement learning" OR abs:"robot") AND (abs:"policy" OR abs:"manipulation" OR abs:"sample efficient"))',
    "quantization_efficient_rl_policy_inference": '((abs:"quantization" OR abs:"quantized" OR abs:"low-bit") AND (abs:"reinforcement learning" OR abs:"policy network" OR abs:"robot" OR abs:"control" OR abs:"edge inference") AND NOT (abs:"large language model" OR abs:"LLM"))',
    "training_pipeline_infrastructure_efficiency": '((abs:"training pipeline" OR abs:"training infrastructure" OR abs:"curriculum learning" OR abs:"data pipeline") AND (abs:"reinforcement learning" OR abs:"robot learning" OR abs:"sample efficient" OR abs:"manipulation"))',
    "small_pretrained_world_models_finetuning": '((abs:"world model" AND (abs:"pretrained" OR abs:"pre-trained" OR abs:"fine-tun" OR abs:"foundation model")) AND (abs:"robot" OR abs:"manipulation" OR abs:"control"))',
    "skill_chaining_sequential_subtask_policies": '((abs:"skill chaining" OR abs:"skill sequencing" OR abs:"subtask" OR abs:"stage-wise") AND (abs:"reinforcement learning" OR abs:"policy") AND (abs:"manipulation" OR abs:"robot"))',
    "best_of_n_critic_selection_test_time_steering": '((abs:"best-of-N" OR abs:"test-time" OR abs:"value-guided" OR abs:"Q-guided") AND (abs:"flow" OR abs:"diffusion") AND (abs:"policy" OR abs:"robot"))',
    "real_world_robot_rl_residual_finetuning": '((abs:"real-world reinforcement learning" OR abs:"residual reinforcement learning" OR abs:"real-world RL") AND (abs:"robot" OR abs:"manipulation"))',
    "affordance_learning_manipulation": '((abs:affordance* OR abs:"actionable part*" OR abs:"interaction point*" OR abs:"contact point*") AND (abs:robot* OR abs:manipulat* OR abs:grasp* OR abs:gripper* OR abs:bimanual OR abs:"dual-arm" OR abs:"articulated object*"))',
    "neural_feature_fields_robotics": '((abs:"neural field*" OR abs:"feature field*" OR abs:"descriptor field*" OR abs:"semantic field*" OR abs:"radiance field*" OR abs:NeRF OR abs:"Gaussian splatting" OR abs:"3D Gaussian*" OR abs:"implicit neural representation*" OR abs:"signed distance field*") AND (abs:robot* OR abs:manipulat* OR abs:grasp* OR abs:navigation OR abs:policy OR abs:policies))',
}

# Reading-priority score for ``build-catalog``: (regex over lowercased title + abstract, weight, theme).
THEMES = [
    ('action chunk|q-chunk|chunked', 3, 'chunk'),
    ('best-of-n|best of n|best-of-\\d+|candidate actions?|rejection sampling|test-time (scaling|steering|selection)|value-guided|q-guided|critic-guided|re-?ranking', 3, 'select'),
    ('flow[- ]matching|flow polic|rectified flow|flow q-learning|one-step (policy|flow)|diffusion polic', 2, 'flow'),
    ('human-in-the-loop|human intervention|intervention|hg-dagger|dagger|shared autonomy|human feedback|human correction', 3, 'hil'),
    ('skill chain|chaining|sequential (skill|subtask)|long-horizon|subtask|multi-stage|stage-wise|skill transition|seam', 2, 'chain'),
    ('rlpd|offline-to-online|offline to online|online fine-?tun|demonstration-?(seeded|guided)|sample[- ]efficient (rl|reinforcement)|real-world (rl|reinforcement)|residual', 2, 'rl'),
    ('quantiz|int8|int4|low-bit|w4a|post-training quantization|\\bptq\\b|\\bqat\\b', 3, 'quant'),
    ('multi-horizon|n-step|horizon critic|temporal abstraction|distributional', 1, 'critic'),
    ('libero', 1, 'libero'),
    ('humanoid|whole-body|bipedal|unitree|\\bg1\\b|\\bh1\\b', 3, 'humanoid'),
    ('reinforcement learning|\\brl\\b|actor-critic|q-learning|q-function|critic', 1, 'rlgen'),
]

# ``trend-counts``: share of papers per trend, first six months of a scan against the last six.
TRENDS = {
    'GRPO / group-relative / RLVR': 'grpo|group relative|verifiable reward|policy gradient.*flow|flow.*policy gradient',
    'test-time compute / steering': 'test-time|inference-time|best-of-n|verifier|steering',
    'agentic / coding agent / LLM agent': 'agentic|coding agent|llm agent|llm-driven|code generation',
    'human video / egocentric': 'egocentric|human video|ego-?exo|human-to-robot',
    'reward / progress model': 'reward model|progress (reward|estimat)|process reward|success detector|verifier',
    'world model / WAM': 'world (action )?model|world-action',
    'real-time / async chunking': 'real-time chunk|asynchronous|streaming|latency|inference delay|rtc',
    'real-world RL / online post-training': 'real-world (rl|reinforcement)|online (rl|reinforcement)|post-training|fleet',
    'one/few-step, distillation': 'one-step|few-step|single-step generation|distill|meanflow|mean flow|consistency model|shortcut',
    'uncertainty / abstain / conformal': 'conformal|abstain|abstention|calibrat|uncertainty',
    'continual / forgetting': 'continual|lifelong|forgetting',
    'tactile / force': 'tactile|force-aware|contact-rich',
    'safety filter / CBF': 'safety filter|barrier function|cbf|safe rl|constrained',
    'quantization / efficient inference (noisy)': 'quantiz|int8|int4|low-bit|speculative|kv[- ]cache|on-device|edge',
    'sim-to-real / digital twin / real2sim': 'sim-to-real|digital twin|real-to-sim|real2sim|gaussian splat',
    'humanoid': 'humanoid',
}
