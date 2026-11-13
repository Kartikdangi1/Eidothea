"""Subfield taxonomy of robotics for tagging papers by title + abstract.

Used by ``analyze_robotics_sweep.py``. Each entry is ``(id, group, label, regex)``; a paper can carry
many tags. The regexes are deliberately broad (recall over precision): they are a triage aid for
counting and for choosing what to read, not a classifier. Groups cover the whole field so that
nothing is left out just because this repo does not touch it.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. manipulation and grasping
    ("grasp", "A manipulation", "Grasping and grasp planning",
     r"\bgrasp|pick[- ]and[- ]place|bin picking|suction"),
    ("dexterous", "A manipulation", "Dexterous and in-hand manipulation",
     r"dexterous|in-hand|multi-?finger|robot(ic)? hand|anthropomorphic hand"),
    ("bimanual", "A manipulation", "Bimanual and dual-arm",
     r"bimanual|dual-arm|two-arm|dual arm|aloha"),
    ("deformable", "A manipulation", "Deformable objects (cloth, rope, liquids)",
     r"deformable(?! (attention|detr|convolution|conv|transformer|mamba|registration))|cloth|garment|fold(ing)? |rope|"
     r"cable manipulation|liquid|pouring|dough"),
    ("contact_rich", "A manipulation", "Contact-rich assembly and insertion",
     r"contact-rich|insertion|peg-in-hole|assembly|screw|snap-fit|connector"),
    ("articulated", "A manipulation", "Tool use and articulated objects",
     r"articulated (object|part|furniture|mechanism|asset)|tool[- ]use|door open|drawer|hinge"),
    ("tactile", "A manipulation", "Tactile, force and compliance",
     r"tactile|force/torque|force-torque|force control|impedance|compliance|haptic|gelsight|slip"),
    ("soft", "A manipulation", "Soft and continuum robots",
     r"soft robot|continuum|soft actuator|pneumatic|tendon-driven|origami"),
    # --- B. learning for control and policies
    ("il", "B learning", "Imitation learning and behavior cloning",
     r"imitation learning|behavior(al)? cloning|learning from demonstration|demonstrations?\b|dagger"),
    ("diffusion_flow", "B learning", "Diffusion and flow-matching policies",
     r"diffusion polic|flow[- ]matching|rectified flow|diffusion model|score-based|consistency polic|"
     r"mean ?flow|shortcut model"),
    ("chunking", "B learning", "Action chunking and real-time execution",
     r"action chunk|chunking|temporal ensembl|real-time chunk|asynchronous (inference|execution)|"
     r"inference delay|streaming policy"),
    ("vla", "B learning", "Vision-language-action and robot foundation models",
     r"vision-language-action|\bvla\b|vlas\b|robot foundation model|generalist (robot )?polic|"
     r"foundation model.{0,40}robot|pi0|\bpi_0|openvla|gr00t|rt-2"),
    ("rl", "B learning", "Reinforcement learning",
     r"reinforcement learning|\brl\b|actor-critic|q-learning|policy gradient|\bppo\b|\bsac\b|td3|"
     r"off-policy|on-policy|offline rl|offline-to-online"),
    ("rl_post", "B learning", "RL fine-tuning and post-training of policies",
     r"post-training|fine-?tun.{0,30}(reinforcement|rl|policy|vla)|policy improvement|"
     r"residual (rl|reinforcement|polic)|self-improv|steer.{0,20}polic|grpo|rlvr"),
    ("hil", "B learning", "Human-in-the-loop, interventions and interactive learning",
     r"human-in-the-loop|intervention|interactive imitation|shared autonomy|human feedback|"
     r"human correction|corrective|hg-dagger|teleoperat.{0,30}(correct|assist)"),
    ("real_rl", "B learning", "Real-world robot RL",
     r"real-world (rl|reinforcement)|real robot.{0,30}(rl|reinforcement)|on-robot|hil-serl|reset-free|"
     r"autonomous (reset|practice)"),
    ("reward", "B learning", "Reward learning, progress and success detection",
     r"reward (model|learning|function|design|shaping)|progress (estimat|reward)|success detect|"
     r"process reward|vlm.{0,30}reward|inverse reinforcement|preference"),
    ("world_model", "B learning", "World models and model-based RL",
     r"world model|world-action|video prediction|dreamer|model-based (rl|reinforcement)|"
     r"latent dynamics|video generation"),
    ("sim2real", "B learning", "Sim-to-real, real-to-sim and digital twins",
     r"sim-to-real|sim2real|real-to-sim|real2sim|domain randomi|system identification|digital twin|"
     r"gaussian splat|reality gap"),
    ("test_time", "B learning", "Test-time compute, verifiers and steering",
     r"test-time|inference-time|best-of-n|verifier|policy steering|value-guided|reranking|"
     r"guidance|rejection sampling"),
    ("safety", "B learning", "Safety, constraints and runtime monitoring",
     r"safety|safe rl|barrier function|\bcbf\b|shielding|runtime monitor|failure detect|"
     r"conformal|abstention|abstain"),
    ("skills", "B learning", "Skills, hierarchy, chaining and continual learning",
     r"skill (chain|librar|discover|compos|transition)|hierarchical|options framework|subtask|"
     r"continual|lifelong|catastrophic forgetting|primitives?\b"),
    ("llm_plan", "B learning", "LLM and VLM planning, code-as-policies, agents",
     r"large language model|\bllm|\bvlm|language model.{0,40}(plan|robot)|code-as-polic|"
     r"task planning|agentic|embodied agent|chain-of-thought|reasoning"),
    ("tamp", "B learning", "Long-horizon task and motion planning",
     r"long-horizon|task and motion planning|\btamp\b|symbolic|behavior tree|task decomposition"),
    ("goal_lang", "B learning", "Goal- and language-conditioned control",
     r"goal-conditioned|language-conditioned|instruction[- ]follow|natural language instruction|"
     r"language-guided"),
    ("adapt", "B learning", "Meta-learning, in-context and few-shot adaptation",
     r"meta-learning|in-context|few-shot|one-shot|zero-shot|test-time adaptation|online adaptation"),
    ("data", "B learning", "Data collection, teleoperation, datasets and scaling",
     r"teleoperation|data collection|(robot|manipulation|demonstration|trajector)\w*.{0,30}dataset|"
     r"dataset.{0,30}(robot|manipulation|demonstration)|scaling law|synthetic data|data generation|"
     r"data augment|mimicgen|data engine|umi\b|exoskeleton glove|motion capture"),
    ("human_video", "B learning", "Learning from human video and retargeting",
     r"egocentric|human video|ego-?exo|human-to-robot|hand pose|retarget|video demonstration|"
     r"in-the-wild video"),
    ("cross_embodiment", "B learning", "Cross-embodiment and generalist transfer",
     r"cross-embodiment|embodiment[- ]agnostic|multi-embodiment|heterogeneous (robot|embodiment)|"
     r"morpholog"),
    ("benchmark", "B learning", "Benchmarks, evaluation and reproducibility",
     r"benchmark|evaluation (protocol|framework)|reproducib|leaderboard|libero|calvin|"
     r"robocasa|maniskill|behavior-1k|robustness (evaluation|benchmark)"),
    ("efficient", "B learning", "Efficient inference, quantization and edge deployment",
     r"quantiz|distillation|pruning|on-device|edge (device|deploy)|embedded|lightweight|"
     r"low-latency|real-time inference|token (pruning|reduction)|speculative|kv[- ]cache"),
    ("action_repr", "B learning", "Action representation and tokenization",
     r"tokeniz|action token|action representation|latent action|vector quantiz|\bfast\b tokenizer"),
    ("perception_manip", "B learning", "3D perception, keypoints and affordances for manipulation",
     r"point cloud|affordance|keypoint|6-?d pose|object pose|depth|nerf|3d scene|scene representation|"
     r"segmentation|visual servo"),
    # --- C. locomotion and whole body
    ("legged", "C locomotion", "Legged locomotion (quadrupeds)",
     r"quadruped|legged|parkour|gait|terrain|hexapod|anymal|go1|go2"),
    ("humanoid_loco", "C locomotion", "Humanoid and bipedal locomotion",
     r"humanoid|biped|bipedal"),
    ("wbc", "C locomotion", "Whole-body control, motion tracking and retargeting",
     r"whole-body|motion tracking|motion imitation|motion retarget|motion prior|amp\b|deepmimic|"
     r"teleoperation.{0,30}humanoid"),
    ("loco_manip", "C locomotion", "Loco-manipulation and mobile manipulation",
     r"loco-?manipulation|mobile manipulat|whole-body manipulation|legged manipulat|"
     r"mobile base.{0,30}arm"),
    ("exo_prosth", "C locomotion", "Exoskeletons, prosthetics and rehabilitation",
     r"exoskeleton|prosthe|rehabilitat|orthosis|wearable robot|assistive"),
    # --- D. mobility and autonomy
    ("nav", "D autonomy", "Navigation and embodied navigation",
     r"navigation|\bvln\b|object[- ]goal|active exploration|path following|obstacle avoidance"),
    ("slam", "D autonomy", "SLAM, localization, mapping and state estimation",
     r"\bslam\b|localization|mapping|odometry|state estimation|loop closure|place recognition|"
     r"kalman|sensor fusion|lidar"),
    ("planning", "D autonomy", "Motion planning, trajectory optimization and MPC",
     r"motion planning|trajectory optimi|model predictive|\bmpc\b|collision avoidance|"
     r"path planning|sampling-based plan|rrt|optimal control"),
    ("driving", "D autonomy", "Autonomous driving",
     r"autonomous driving|self-driving|end-to-end driving|driving polic|trajectory prediction|"
     r"bev\b|carla|nuscenes"),
    ("aerial", "D autonomy", "Aerial robots and drones",
     r"drone|uav|quadrotor|quadcopter|aerial|multirotor|flight"),
    ("field", "D autonomy", "Field, underwater, space, agriculture and construction",
     r"underwater|marine|auv\b|space robot|planetary|lunar|agricultur|harvest|construction site|"
     r"inspection robot|pipe inspection|disaster|search and rescue|nuclear"),
    ("multi_robot", "D autonomy", "Multi-robot, swarm and fleets",
     r"multi-?robot|swarm|multi-agent|fleet|cooperative|formation control|decentralized"),
    # --- E. interaction and applications
    ("hri", "E interaction", "Human-robot interaction and collaboration",
     r"human-robot (interaction|collaboration)|\bhri\b|handover|social robot|co-?bot|proxemics"),
    ("medical", "E interaction", "Medical and surgical robotics",
     r"surgical|surgery|medical robot|ultrasound|endoscop|catheter|needle|clinical|dental"),
    ("industrial", "E interaction", "Industrial, logistics and warehouse",
     r"industrial|warehouse|logistics|manufactur|palletiz|depalletiz|assembly line|factory|"
     r"welding|painting|machining"),
    ("household", "E interaction", "Household and service tasks",
     r"household|kitchen|cooking|laundry|dishwash|home robot|service robot|domestic|tidying|"
     r"restaurant|hospitality"),
    ("micro_bio", "E interaction", "Micro/nano and bio-inspired robots",
     r"microrobot|nanorobot|magnetic (micro|robot)|bio-inspired|biomimetic|insect|fish robot|"
     r"snake robot|climbing robot"),
    # --- F. hardware, theory and infrastructure
    ("hardware", "F infrastructure", "Hardware, actuators and mechanism design",
     r"actuator|gripper design|mechanism design|low-cost (robot|arm|gripper)|open-source (hardware|robot)|"
     r"3d-printed|joint design|robot design|so-100|so-101"),
    ("control_theory", "F infrastructure", "Control theory and dynamics learning",
     r"adaptive control|robust control|lyapunov|koopman|dynamics learning|system identification|"
     r"passivity|sliding mode|feedback linearization|disturbance observer"),
    ("kin_calib", "F infrastructure", "Kinematics, dynamics and calibration",
     r"inverse kinematics|kinematic (calibration|model|chain)|calibration|hand-eye|dynamics model|jacobian|"
     r"singularit"),
    ("sim_platform", "F infrastructure", "Simulators and physics engines",
     r"simulator|physics engine|mujoco|isaac|genesis|differentiable simulat|gpu-accelerated|"
     r"parallel simulat|pybullet|mjx|warp"),
    ("software", "F infrastructure", "Software frameworks, middleware and toolkits",
     r"\bros\b|ros 2|ros2|middleware|framework for robot|open-source (library|toolkit|framework)|"
     r"software stack|toolbox"),
    ("security_ethics", "F infrastructure", "Security, adversarial robustness, ethics and regulation",
     r"adversarial (attack|vulnerab|robust|patch|example)|backdoor|jailbreak|privacy|ethic|regulat|"
     r"safety standard|certif|liability|formal verification"),
]

# Every pattern is lowercase ASCII (tests/test_taxonomy_patterns.py), so the text is lowercased once and
# matched without re.I, which is ~3x faster over a full harvest.
_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
