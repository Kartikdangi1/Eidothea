"""Taxonomy of legged running: sim-to-real, tendon and elastic legs, speed, RL recipe, actuators, rewards.

Same contract as ``robotics_taxonomy.py`` (``SUBFIELDS``, ``tag``, ``tag_title``), so it plugs into
``eidothea analyze-sweep --taxonomy legged_running`` and ``scan-to-sweep``. Groups mirror the
``legged_running`` probe set. Regexes are broad (recall over precision) and lowercase ASCII, as
``tests/test_taxonomy.py`` enforces.
"""

# ruff: noqa: E501  (regex tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. sim-to-real gap
    ("sysid", "A sim2real", "System identification and real-to-sim calibration",
     r"system identification|parameter identification|real-to-sim|real2sim|simulator calibration|differentiable simulat|"
     r"reality gap|sim-to-real gap|sim2real gap"),
    ("actuator_model", "A sim2real", "Actuator and motor models (learned or analytic)",
     r"actuator (network|model|dynamics|identification)|motor model|dc motor|torque-speed|back-?emf|motor saturation|"
     r"velocity limit|torque limit"),
    ("dr", "A sim2real", "Domain and dynamics randomisation",
     r"domain randomi|dynamics randomi|randomi[sz]ed (dynamics|physics|simulation)|parameter randomi"),
    ("adaptation", "A sim2real", "Online adaptation, privileged teacher-student, RMA",
     r"rapid motor adaptation|\brma\b|teacher-student|privileged (information|observation|learning)|online adaptation|"
     r"adaptation module"),
    ("real_correction", "A sim2real", "Residual, grounded and real-data correction of simulators",
     r"grounded (action|simulation)|residual (dynamics|physics|model)|delta action|real-world fine-?tuning|learned simulator"),
    ("contact", "A sim2real", "Contact and ground modelling",
     r"contact (model|dynamics|parameters|simulation)|soft contact|friction (model|estimation|cone)|foot[- ]ground|"
     r"ground (reaction|contact|model)|compliant contact|impact model"),
    ("gpu_sim", "A sim2real", "GPU and differentiable physics simulators",
     r"mujoco|\bmjx\b|mjwarp|playground|isaac (lab|sim|gym)|genesis|brax|massively parallel (simulat|physics)|"
     r"gpu[- ]accelerated (simulat|physics)|physics engine"),
    ("sim_sim", "A sim2real", "Sim-to-sim and simulator comparison",
     r"sim-to-sim|cross-simulator|simulator (mismatch|comparison|discrepanc)|physics engine (comparison|benchmark)"),
    ("latency", "A sim2real", "Latency, delay and control-rate effects",
     r"latency|actuation delay|control delay|communication delay|observation delay|control (rate|frequency)"),
    # --- B. tendons, elasticity, bio-inspired legs
    ("tendon_sim", "B tendon leg", "Tendon and cable simulation and modelling",
     r"tendon|cable[- ]driven|cable model|capstan|bowden|pulley|winch|wire[- ]driven"),
    ("birdbot", "B tendon leg", "BirdBot, bird and ostrich-inspired legs",
     r"birdbot|bird[- ]inspired|bird leg|avian|ostrich|digitigrade|guinea fowl|passive[- ]compliant leg|tendon[- ]driven leg"),
    ("elastic_leg", "B tendon leg", "Elastic, spring and energy-storing legs",
     r"series[- ]elastic|parallel[- ]elastic|elastic leg|compliant leg|spring[- ]loaded|leg stiffness|spring-mass|"
     r"energy (storage|recovery)|passive dynamics|passive compliance"),
    ("musculo", "B tendon leg", "Musculoskeletal and muscle-tendon control",
     r"musculoskeletal|muscle-tendon|muscle[- ]actuated|myosuite|hill-type|muscle model|biarticular|bi-articular|antagonistic"),
    ("biomech", "B tendon leg", "Animal and human locomotion biomechanics",
     r"biomechanic|cost of transport|animal locomotion|stance phase|swing phase|ground reaction force|energetics"),
    # --- C. fast running and gait
    ("fast_running", "C running", "High-speed running, sprinting, speed records",
     r"high-speed|fast running|sprint|speed record|maximum speed|top speed|fastest|running speed|high speed locomotion"),
    ("flight_phase", "C running", "Flight phase, bounding, galloping, hopping",
     r"flight phase|aerial phase|bounding|gallop|hopping|hopper|running gait|flying trot|pronk"),
    ("biped_running", "C running", "Bipedal and humanoid running",
     r"bipedal running|biped running|humanoid running|running (biped|humanoid)|running robot"),
    ("gait_energy", "C running", "Gait energetics and efficient locomotion",
     r"energy[- ]efficien|cost of transport|power consumption|efficient (gait|locomotion)|gait (transition|generation)"),
    ("codesign", "C running", "Morphology and hardware co-design",
     r"co-?design|co-?optimi|morphology optimi|design optimi|hardware (optimi|co)|differentiable design"),
    ("mpc_to", "C running", "MPC, trajectory optimisation and model-based control",
     r"model predictive|\bmpc\b|trajectory optimi|centroidal|whole-body (mpc|control)|contact-implicit|zero moment point|"
     r"\bzmp\b|capture point|divergent component"),
    # --- D. learning recipe
    ("rl_legged", "D learning", "RL for legged locomotion",
     r"reinforcement learning.{0,80}(legged|quadruped|biped|humanoid|locomotion)|(legged|quadruped|biped|humanoid|locomotion).{0,80}reinforcement learning"),
    ("cpg_prior", "D learning", "CPG, periodic and phase-based priors",
     r"central pattern generator|\bcpg\b|periodic reward|gait prior|phase variable|phase-based|periodic (prior|policy|motion)|oscillator"),
    ("push_robust", "D learning", "Push recovery, robustness and balance",
     r"push recovery|disturbance (rejection|recovery)|balance recovery|perturbation|robust(ness)? (locomotion|policy)|fall recovery"),
    ("reward_curr", "D learning", "Reward design and curricula",
     r"reward (design|shaping|engineering)|curriculum|adversarial (motion|prior)"),
    ("fast_train", "D learning", "Fast and sample-efficient RL training",
     r"sample[- ]efficient|train(ing)? in (minutes|seconds)|minutes of training|fast (training|policy learning)|massively parallel|"
     r"fasttd3"),
    ("motion_prior", "D learning", "Motion priors, imitation of animals and references",
     r"motion prior|motion imitation|deepmimic|\bamp\b|animal (motion|data)|reference motion|mocap|motion capture"),
    # --- E. hardware that bounds the result
    ("qdd", "E hardware", "Quasi-direct-drive and proprioceptive leg actuators",
     r"quasi[- ]direct[- ]drive|\bqdd\b|proprioceptive actuator|torque[- ]dense|high[- ]torque[- ]density|back-?drivab"),
    ("thermal_limits", "E hardware", "Thermal and electrical limits of drives",
     r"thermal (model|limit)|overheat|motor temperature|current limit|power limit|battery (voltage|sag)"),
]

_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
