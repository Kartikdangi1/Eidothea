"""Legged running: closing the sim-to-real gap, elastic and tendon-driven legs, speed, and the RL recipe.

Topic probes for ``eidothea scan-arxiv-topics --set legged_running``. Probe names carry their group:

* ``sim_``  shrinking the sim-to-real gap: system identification, actuator networks, domain randomisation,
  adaptation, contact modelling, GPU simulators;
* ``ten_``  tendon, cable and elastic-leg physics, bird-inspired passive-compliant legs, musculoskeletal RL;
* ``run_``  fast running: sprinting, flight phases, energy-efficient gaits, co-design, MPC;
* ``rl_``   training recipe: massively parallel RL, CPG and periodic priors, perturbation robustness;
* ``act_``  motor limits, quasi-direct drives and actuation delay;
* ``rw_``   reward and command design for velocity-conditioned locomotion RL.

``LEG`` and ``RL`` are ready-made clauses. Run one group with ``--only sim_``. The ``legged_running``
taxonomy tags a full harvest along the same lines.
"""

LEG = '(abs:legged OR abs:quadruped OR abs:biped* OR abs:humanoid OR abs:"robot leg" OR abs:locomotion)'
RL = '(abs:"reinforcement learning" OR abs:"deep RL")'

PROBES: dict[str, str] = {
    # --- sim-to-real gap
    "sim_actuator_net": '(abs:"actuator network" OR abs:"actuator model" OR abs:"motor model" OR abs:"actuator dynamics") AND abs:real AND ' + LEG,
    "sim_sysid_legged": '(abs:"system identification" OR abs:"parameter identification" OR abs:"real-to-sim" OR abs:"sim-to-real gap" OR abs:"reality gap") AND ' + LEG,
    "sim_domain_rand": '(abs:"domain randomization" OR abs:"domain randomisation" OR abs:"dynamics randomization") AND ' + LEG,
    "sim_adaptation": '(abs:"online adaptation" OR abs:"rapid motor adaptation" OR abs:"privileged information" OR abs:"teacher-student") AND ' + LEG,
    "sim_real_correction": '(abs:"sim-to-real" OR abs:"sim2real") AND (abs:"real-world fine-tuning" OR abs:"residual dynamics" OR abs:"delta action" OR abs:"grounded action transformation" OR abs:"learned simulator") AND abs:robot*',
    "sim_contact_model": '(abs:"contact model" OR abs:"contact parameters" OR abs:"friction estimation" OR abs:"contact identification" OR abs:"soft contact" OR abs:"ground model") AND (abs:legged OR abs:locomotion OR abs:robot*)',
    "sim_gpu_mujoco": '(abs:MuJoCo OR abs:MJX OR abs:"MuJoCo Warp" OR abs:"MuJoCo Playground" OR abs:"Isaac Lab" OR abs:Genesis) AND (abs:GPU OR abs:"massively parallel") AND (abs:locomotion OR abs:legged OR abs:robot*)',
    "sim_cross_sim": '(abs:"cross-simulator" OR abs:"sim-to-sim" OR abs:"simulator mismatch" OR abs:"physics engine comparison") AND abs:robot*',
    # --- tendon / elastic legs
    "ten_tendon_sim": '(abs:tendon OR abs:cable) AND (abs:simulat* OR abs:"physics engine" OR abs:MuJoCo) AND (abs:robot* OR abs:leg OR abs:musculoskeletal)',
    "ten_birdbot": '(abs:BirdBot OR abs:"bird-inspired" OR abs:"bird leg" OR abs:ostrich OR abs:digitigrade OR abs:"tendon-driven leg" OR abs:"passive compliant leg" OR abs:"avian locomotion") AND (abs:leg OR abs:locomotion OR abs:running OR abs:walking OR abs:gait) ANDNOT (abs:flapping OR abs:wing OR abs:solver OR abs:constraint)',
    "ten_elastic_leg": '(abs:"series elastic" OR abs:"parallel elastic" OR abs:"elastic leg" OR abs:"compliant leg" OR abs:"energy storage") AND (abs:running OR abs:hopping OR abs:locomotion) AND abs:robot*',
    "ten_musculoskeletal_rl": '(abs:musculoskeletal OR abs:"muscle-tendon" OR abs:"muscle-actuated" OR abs:MyoSuite) AND (abs:"reinforcement learning" OR abs:"deep RL" OR abs:policy)',
    "ten_cable_friction": '(abs:capstan OR abs:"cable friction" OR abs:"tendon friction" OR abs:"tendon slack" OR abs:"cable slack" OR abs:"cable-driven") AND (abs:model* OR abs:simulat*) AND abs:robot*',
    "ten_bio_mechanics": '(abs:"bird locomotion" OR abs:avian OR abs:ostrich OR abs:"guinea fowl" OR abs:"running birds") AND (abs:biomechanic* OR abs:"leg stiffness" OR abs:"spring-mass" OR abs:energy)',
    # --- fast running
    "run_fast_legged": '(abs:"high-speed" OR abs:"fast running" OR abs:sprint* OR abs:"speed record" OR abs:"maximum speed" OR abs:fastest) AND ' + LEG,
    "run_flight_phase": '(abs:"flight phase" OR abs:"aerial phase" OR abs:"running gait" OR abs:"spring-mass" OR abs:bounding OR abs:galloping) AND ' + LEG,
    "run_bipedal_running": '(abs:"bipedal running" OR abs:"biped running" OR abs:"humanoid running" OR abs:"100m dash" OR abs:"100 m dash" OR abs:"human-like running" OR (abs:sprinting AND abs:humanoid))',
    "run_energy_gait": '(abs:"cost of transport" OR abs:"energy-efficient" OR abs:"energy efficiency") AND (abs:gait OR abs:locomotion) AND ' + RL,
    "run_codesign": '(abs:co-design OR abs:codesign OR abs:"morphology optimization" OR abs:"design optimization") AND ' + LEG + ' AND (abs:"reinforcement learning" OR abs:simulat*)',
    "run_mpc_to": '(abs:"model predictive control" OR abs:"trajectory optimization" OR abs:centroidal) AND (abs:running OR abs:"high-speed" OR abs:hopping OR abs:bounding) AND ' + LEG,
    # --- RL recipe
    "rl_fast_train": '(abs:"massively parallel" OR abs:minutes OR abs:"fast training" OR abs:"sample-efficient") AND ' + RL + ' AND ' + LEG,
    "rl_cpg_prior": '(abs:CPG OR abs:"central pattern generator" OR abs:"periodic reward" OR abs:"gait prior" OR abs:"phase variable") AND (abs:"reinforcement learning" OR abs:learning) AND abs:robot*',
    "rl_push_robust": '(abs:"push recovery" OR abs:perturbation OR abs:"disturbance rejection" OR abs:"balance recovery") AND ' + RL + ' AND ' + LEG,
    "rl_planar_boom": '(abs:"sagittal plane" OR abs:planar OR abs:"2D") AND (abs:biped* OR abs:hopp* OR abs:"one-legged" OR abs:"single leg") AND (abs:"reinforcement learning" OR abs:"deep RL" OR abs:policy) ANDNOT (abs:manipulation OR abs:grasp*)',
    "rl_reward_curriculum": '(abs:"reward design" OR abs:"reward shaping" OR abs:curriculum) AND ' + LEG + ' AND ' + RL,
    # --- actuators and drives
    "act_motor_limits": '(abs:"torque-speed" OR abs:"back-EMF" OR abs:"DC motor model" OR abs:"motor saturation" OR abs:"field weakening" OR abs:"flux weakening" OR abs:"operating region" OR abs:"actuator limits") AND (abs:learning OR abs:simulat*) AND ' + LEG,
    "act_qdd_leg": '(abs:"quasi-direct drive" OR abs:"proprioceptive actuator" OR abs:"torque density") AND ' + LEG,
    "act_latency_delay": '(abs:"control latency" OR abs:"actuation delay" OR abs:"communication delay" OR abs:"observation delay") AND (abs:"reinforcement learning" OR abs:"sim-to-real") AND ' + LEG,
    # --- reward / command design
    "rw_vel_tracking": '(abs:"velocity tracking" OR abs:"velocity command" OR abs:"command tracking" OR abs:"tracking reward") AND (abs:"reward design" OR abs:"reward function" OR abs:"reward terms" OR abs:"reward shaping" OR abs:"reward formulation") AND ' + LEG,
    "rw_cmd_sampling": '(abs:"command sampling" OR abs:"command curriculum" OR abs:"velocity curriculum" OR abs:"command scheduling" OR abs:"speed curriculum" OR abs:"commanded velocity") AND ' + RL + ' AND ' + LEG,
    "rw_periodic_gait": '(abs:"periodic reward" OR abs:"gait reward" OR abs:"contact schedule" OR abs:"clock-based" OR abs:"clock input" OR abs:"phase-based reward" OR abs:"foot contact reward") AND (abs:biped* OR abs:humanoid OR abs:quadruped OR abs:legged)',
    "rw_reg_terms": '(abs:"power penalty" OR abs:"energy penalty" OR abs:"torque penalty" OR abs:"action rate" OR abs:"smoothness reward" OR abs:"regularization terms" OR abs:"regularisation terms" OR abs:"reward weights") AND ' + RL + ' AND ' + LEG,
    "rw_sparse_to_dense": '(abs:"local minima" OR abs:"standing still" OR abs:"stand still" OR abs:"early termination" OR abs:"reward hacking" OR abs:"termination condition") AND ' + RL + ' AND ' + LEG,
}

GROUPS: dict[str, tuple[str, ...]] = {
    'sim-to-real gap': (
        'sim_actuator_net',
        'sim_sysid_legged',
        'sim_domain_rand',
        'sim_adaptation',
        'sim_real_correction',
        'sim_contact_model',
        'sim_gpu_mujoco',
        'sim_cross_sim',
    ),
    'tendon / elastic legs': (
        'ten_tendon_sim',
        'ten_birdbot',
        'ten_elastic_leg',
        'ten_musculoskeletal_rl',
        'ten_cable_friction',
        'ten_bio_mechanics',
    ),
    'fast running': (
        'run_fast_legged',
        'run_flight_phase',
        'run_bipedal_running',
        'run_energy_gait',
        'run_codesign',
        'run_mpc_to',
    ),
    'RL recipe': (
        'rl_fast_train',
        'rl_cpg_prior',
        'rl_push_robust',
        'rl_planar_boom',
        'rl_reward_curriculum',
    ),
    'actuators and drives': (
        'act_motor_limits',
        'act_qdd_leg',
        'act_latency_delay',
    ),
    'reward / command design': (
        'rw_vel_tracking',
        'rw_cmd_sampling',
        'rw_periodic_gait',
        'rw_reg_terms',
        'rw_sparse_to_dense',
    ),
}
