"""Whole-humanoid taxonomy: one group per sub-repository of an open-source humanoid (RoboParty RPO layout).

Same contract as ``robotics_taxonomy.py`` and ``actuator_taxonomy.py`` (``SUBFIELDS``, ``tag``, ``tag_title``), so it
plugs into ``robot_map.py`` and ``analyze_robotics_sweep.py --taxonomy humanoid_taxonomy``.

Groups follow the repositories a team has to staff to build one complete robot:

* ``rpo_hardware``        mechanical structure, CAD/manufacturing, PCB and power electronics, BOM and cost; the
                          actuator subfields of ``actuator_taxonomy.py`` are included here unchanged
* ``roboparty_deploy``    ROS 2 deployment, middleware, real-time, state estimation, IMU and motor integration
* ``roboparty_train``     RL algorithms, training environments, simulation configs, sim2sim and sim2real
* ``rpo_description``     URDF/MJCF models, inertial and contact identification, meshes, digital twins
* ``roboparty_firmware``  embedded software, motor-control firmware, CAN/EtherCAT/USB bridges, edge compute
* ``rpo_appearance``      exterior shell, covers, industrial design, human acceptance, noise, safety padding
* ``roboparty_navigation`` localization, mapping, planning, footstep and terrain perception for a legged base
* ``roboparty_xr_teleop`` XR teleoperation, retargeting, haptics, latency, data collection for imitation
* ``robot_manipulation``  grasping, dexterous and bimanual manipulation, contact-rich tasks, tactile sensing, tool use,
                          deformable objects, imitation and diffusion policies; reused from ``robotics_taxonomy.py``

Each entry is ``(id, group, label, regex)``. Regexes are broad (recall over precision) and lowercase ASCII
(tests/test_taxonomy_patterns.py). They are a triage aid for counting and for choosing what to read, not a classifier.
"""

# ruff: noqa: E501  (regex tables read better on one line)

from __future__ import annotations

import re

from eidothea.taxonomy.actuator_taxonomy import SUBFIELDS as _ACT
from eidothea.taxonomy.robotics_taxonomy import SUBFIELDS as _ROB

# The actuator subfields keep their ids; only the group name changes so the report lists them under hardware.
_ACTUATORS = [(i, "rpo_hardware: actuators", lab, rx) for i, _g, lab, rx in _ACT]

# Manipulation is not a repository of its own in the RPO layout, but a humanoid is judged by what its hands can do, so the
# manipulation subfields of the general robotics taxonomy are reused unchanged under their own group.
_MANIP_IDS = ("grasp", "dexterous", "bimanual", "deformable", "contact_rich", "articulated", "tactile", "soft", "il",
              "diffusion_flow", "chunking", "perception_manip")
_MANIPULATION = [(i, "robot_manipulation", lab, rx) for i, _g, lab, rx in _ROB if i in _MANIP_IDS] + [
    ("man_handover", "robot_manipulation", "Handover, human-robot object exchange and household tasks",
     r"handover|hand-over|object exchange|human-robot (collaboration|interaction).{0,40}(object|assembly)|household task|kitchen task|"
     r"daily (living )?(task|activit)|tidying|pour\w*|laundry|dishwash"),
    ("man_force", "robot_manipulation", "Force, impedance and compliance control for manipulation",
     r"impedance control|admittance control|force control|compliance control|hybrid force|contact force (control|regulation)|"
     r"force[- ]torque (sensor|feedback)|compliant manipulation|wrench control|variable impedance"),
    ("man_bench", "robot_manipulation", "Manipulation benchmarks, datasets and evaluation",
     r"libero|calvin|robocasa|maniskill|robomimic|rlbench|behavior-1k|manipulation (benchmark|dataset)|grasp(ing)? (benchmark|dataset)|"
     r"graspnet|dex-?ycb|open x-embodiment|droid dataset|bridgedata|real-world manipulation (benchmark|evaluation)"),
]

SUBFIELDS: list[tuple[str, str, str, str]] = _ACTUATORS + _MANIPULATION + [
    # --- rpo_hardware: structure, CAD, PCB, BOM
    ("hw_structure", "rpo_hardware", "Lightweight structure, links and frames",
     r"topology optimi|lightweight (structure|link|frame|design)|carbon[- ]fib\w+ (link|tube|frame)|magnesium|structural stiffness|"
     r"link design|sandwich (structure|panel)|aluminum (frame|link)|monocoque|hollow (link|structure)"),
    ("hw_kinematics", "rpo_hardware", "Joint layout, degrees of freedom and leg/waist/arm kinematics",
     r"degrees? of freedom.{0,40}(humanoid|leg|arm|waist)|(humanoid|biped).{0,40}degrees? of freedom|leg (kinematic|mechanism|design)|"
     r"parallel (ankle|leg|waist)|ankle (mechanism|design)|waist (joint|mechanism)|hip (joint|mechanism) design|series-parallel|"
     r"closed[- ]chain (leg|ankle)|knee (mechanism|design)|shoulder (mechanism|design)|neck (mechanism|joint)"),
    ("hw_mass_dist", "rpo_hardware", "Mass distribution, inertia and centre of mass",
     r"mass distribution|leg inertia|inertia (reduction|distribution)|distal mass|centroidal|center of mass (placement|location)|"
     r"torso (mass|design)|proximal (actuation|mass)|reflected inertia"),
    ("hw_hand", "rpo_hardware", "Humanoid hands and grippers (mechanical design)",
     r"(dexterous|robot(ic)?|humanoid|anthropomorphic) hand (design|hardware|mechanism)|underactuated hand|tendon[- ]driven hand|"
     r"hand design|finger (mechanism|design)|gripper design|fingertip (sensor|design)|palm design|prosthetic hand"),
    ("hw_sensors", "rpo_hardware", "Onboard sensors: IMU, force/torque, tactile skin, cameras",
     r"imu (selection|calibration|placement)|inertial measurement unit|force[- ]torque sensor|foot (force|sensor)|tactile (skin|sensor)|"
     r"electronic skin|depth camera|stereo camera|lidar (mount|placement)|sensor (suite|placement|integration)|proprioceptive sensing"),
    ("hw_pcb", "rpo_hardware", "PCB, power electronics and wiring",
     r"\bpcb\b|printed circuit|schematic|motor driver (board|design)|power distribution|power board|wiring harness|connector|"
     r"hollow[- ]shaft (wiring|cabling)|cable routing|slip ring|electronics (integration|design)|\bemi\b|electromagnetic interference"),
    ("hw_battery", "rpo_hardware", "Battery, power budget and charging",
     r"battery (pack|management|life|swap|capacity|design)|\bbms\b|power budget|energy storage (system|for robots)|"
     r"charging (station|dock)|hot[- ]swap|runtime of (the )?robot|operating time|supercapacitor|lipo|lithium"),
    ("hw_dfm", "rpo_hardware", "Design for manufacture, modularity, cost and BOM",
     r"design for (manufactur|assembly|maintenance)|\bdfm\b|\bbom\b|bill of materials|cost[- ]effective (humanoid|robot|design)|low[- ]cost (humanoid|robot)|"
     r"modular (humanoid|robot|actuator|joint)|mass production|off-the-shelf|3d[- ]print\w* (humanoid|robot|part)|injection mould|die[- ]cast|cnc|supply chain"),
    ("hw_thermal_sys", "rpo_hardware", "Robot-level thermal design and cooling",
     r"thermal (design|management).{0,40}(robot|humanoid|legged)|(robot|humanoid|legged).{0,40}thermal (design|management)|"
     r"heat (dissipation|sink).{0,30}(robot|humanoid)|fan[- ]cool|liquid[- ]cool\w* (humanoid|robot)|motor overheat"),
    ("hw_safety_hw", "rpo_hardware", "Hardware safety: e-stop, brakes, fall protection, damage tolerance",
     r"emergency stop|e-stop|fall protect|fall damage|damage[- ](tolerant|resilient)|impact (protection|absorb)|airbag|crash|"
     r"fail[- ]safe|safe torque off|\bsto\b|power[- ]off brake|collision protection|robust(ness)? to falls?"),
    ("hw_platforms", "rpo_hardware", "Humanoid platform designs and system papers",
     r"(we|this paper) (present|introduce|describe).{0,60}humanoid (robot|platform)|humanoid (robot )?platform|full-?size humanoid|open-?source humanoid|"
     r"humanoid (hardware|system) design|bipedal (robot )?(design|platform)|child-?size humanoid|miniature humanoid|humanoid robot (design|development)"),
    # --- roboparty_deploy: ROS 2, middleware, real time, state estimation
    ("dep_ros2", "roboparty_deploy", "ROS 2 and robot middleware",
     r"\bros ?2\b|ros 2|robot operating system|\bdds\b|zenoh|middleware|micro-?ros|ros2_control|ros 2 (node|executor|real-time|latency)|"
     r"message passing|publish[- ]subscribe|rclcpp|ament"),
    ("dep_realtime", "roboparty_deploy", "Real-time systems, scheduling and latency",
     r"real-?time (linux|kernel|operating system)|preempt[_-]?rt|worst-case execution|\brtos\b|time-?sensitive networking|executor (latency|model)|"
     r"hard real-?time|cyclictest|ros 2.{0,30}(latency|real-?time)|(latency|real-?time).{0,30}ros 2"),
    ("dep_control_stack", "roboparty_deploy", "Control software stack and whole-body controllers",
     r"whole-body control(ler)? (framework|software|stack)|control (framework|architecture|software) for (humanoid|legged)|open-source (controller|control)|"
     r"torque control framework|walking controller|operational space|task[- ]space inverse dynamics|qp[- ]based (control|controller)|inverse dynamics controller"),
    ("dep_policy_infer", "roboparty_deploy", "Policy deployment and onboard inference",
     r"onnx|tensorrt|openvino|torchscript|onboard (inference|policy)|policy deployment|deploy\w* (the )?(learned )?polic|real-?time inference|"
     r"inference (latency|speed)|jetson|embedded gpu|edge (inference|device)|quantiz"),
    ("dep_state_est", "roboparty_deploy", "State estimation and proprioceptive fusion",
     r"state estimation|base (velocity|state) estimat|kalman filter|invariant (ekf|kalman)|contact estimation|kinematic[- ]inertial|leg odometry|"
     r"imu (fusion|bias|preintegration)|proprioceptive (odometry|estimat)|complementary filter|attitude estimation"),
    ("dep_motor_io", "roboparty_deploy", "Motor and IMU drivers, buses and integration",
     r"can bus|can-?fd|ethercat|usb[- ]?(to[- ])?can|serial (bus|protocol)|motor (driver|communication|interface)|imu (driver|interface|integration)|"
     r"actuator (driver|interface|protocol)|hardware interface|encoder (interface|reading)|sensor (driver|integration)|bus communication"),
    ("dep_timesync", "roboparty_deploy", "Time synchronization, logging and diagnostics",
     r"time synchroni[sz]ation|clock sync\w*|\bptp\b|timestamp (alignment|synchron)|data logging|rosbag|robot telemetry|diagnostics (framework|system)|"
     r"health monitor\w*|fault detect.{0,30}(robot|humanoid)|runtime monitor\w*"),
    ("dep_hil", "roboparty_deploy", "Hardware-in-the-loop, containers and deployment tooling",
     r"hardware-in-the-loop|\bhil\b test|docker|container\w*|continuous integration|\bci/cd\b|over-the-air|\bota\b update|reproducible (deployment|build)|"
     r"software (deployment|packag)|cross-?compil|yocto|nixos"),
    ("dep_calib", "roboparty_deploy", "Calibration: joint zero, kinematics, sensors",
     r"joint (zero|offset) calibration|kinematic calibration|encoder calibration|imu calibration|hand-eye calibration|extrinsic calibration|"
     r"self-calibration|calibrat\w+ (of )?(humanoid|legged|robot) (joint|kinematic)"),
    # --- roboparty_train: RL, training envs, simulation, sim2sim
    ("tr_rl_algo", "roboparty_train", "RL algorithms for locomotion and control",
     r"\bppo\b|proximal policy|\bsac\b|soft actor|td3|off-policy|on-policy|actor-critic|policy gradient|trust region|rl algorithm|"
     r"massively parallel|large-scale (rl|reinforcement)|sample[- ]efficien\w+ (rl|reinforcement)|distributional rl|model-based rl"),
    ("tr_envs", "roboparty_train", "Training environments and simulators for humanoids",
     r"isaac ?(gym|sim|lab)|mujoco( playground| mjx)?|\bmjx\b|genesis (simulator|engine)|\bmjlab\b|maniskill|brax|nvidia warp|"
     r"gpu[- ]accelerated (simulat|physics)|parallel simulat|simulation (framework|environment|platform) for (humanoid|legged)|humanoid-?gym|legged_gym"),
    ("tr_humanoid_loco", "roboparty_train", "Humanoid locomotion with RL",
     r"humanoid.{0,40}(locomotion|walking|running|jumping|parkour|stairs|terrain)|bipedal (locomotion|walking|running)|"
     r"learning[- ]based (humanoid|biped)|rl[- ]based (humanoid|biped)|humanoid (gait|balance)"),
    ("tr_wb_tracking", "roboparty_train", "Whole-body motion tracking, imitation and retargeting",
     r"motion tracking|motion imitation|deepmimic|\bamp\b|adversarial motion prior|motion retarget|retargeting|whole-body (tracking|imitation|control policy)|"
     r"human motion (imitation|tracking|data)|mocap|kinematic retargeting|general motion tracking|humanoid (motion|skill) (learning|imitation)"),
    ("tr_sim2real", "roboparty_train", "Sim-to-real, domain randomization and actuator gaps",
     r"sim-?to-?real|sim2real|reality gap|domain randomi|system identification|actuator (network|model|gap)|real-to-sim|"
     r"zero-shot (transfer|deployment)|dynamics (randomi|mismatch)|latency randomi"),
    ("tr_sim2sim", "roboparty_train", "Sim-to-sim transfer and cross-simulator validation",
     r"sim-?to-?sim|cross-?simulator|simulator[- ]agnostic|between simulators|validate\w* in mujoco|isaac.{0,40}mujoco|mujoco.{0,40}isaac|"
     r"physics engine (differences|comparison|gap)|simulator (discrepanc|comparison)"),
    ("tr_reward_curr", "roboparty_train", "Reward design, curriculum and teacher-student learning",
     r"reward (design|shaping|function|engineering)|curriculum|teacher-student|privileged (information|learning)|asymmetric actor|"
     r"auto-?curricul|reward hacking|eureka|llm[- ]generated reward|style reward"),
    ("tr_perceptive", "roboparty_train", "Perceptive and terrain-aware locomotion policies",
     r"perceptive locomotion|height ?map|elevation map|terrain (perception|aware|representation)|depth[- ]based (locomotion|policy)|"
     r"vision-based (locomotion|humanoid)|egocentric depth|stair climbing|parkour"),
    ("tr_loco_manip", "roboparty_train", "Humanoid loco-manipulation and whole-body manipulation",
     r"loco-?manipulation|whole-body manipulation|humanoid manipulation|mobile manipulation.{0,30}humanoid|humanoid.{0,40}(carry|lift|push|pull|door)|"
     r"bimanual humanoid|humanoid (box|object) (carrying|transport)"),
    ("tr_fm_vla", "roboparty_train", "Vision-language-action and foundation models for humanoids",
     r"vision-language-action|\bvla\b|foundation model.{0,40}(humanoid|robot)|humanoid foundation|generalist (humanoid|policy)|gr00t|"
     r"behavior foundation model|large (behavior|motion) model|language-conditioned humanoid|pi0|openvla"),
    ("tr_motion_gen", "roboparty_train", "Motion generation: diffusion, text-to-motion, planning priors",
     r"text-to-motion|motion diffusion|diffusion[- ]based (motion|policy)|motion generation|motion (prior|latent|tokeni)|generative (motion|policy)|"
     r"flow matching.{0,30}(motion|humanoid)|motion planning.{0,30}humanoid"),
    ("tr_recovery", "roboparty_train", "Fall detection, fall recovery and get-up",
     r"fall (recovery|mitigation)|humanoid fall|biped fall|get-?up|stand(ing)?[- ]up (policy|motion|from)|recovery policy|push recovery|"
     r"capture point|balance recovery|lying (down|posture)"),
    ("tr_safe_rl", "roboparty_train", "Safe RL, constraints and robustness",
     r"safe (rl|reinforcement)|constrained (rl|policy|reinforcement)|safety[- ]critical|control barrier|\bcbf\b|shielding|lipschitz|"
     r"smooth(ness)? (policy|regulari)|robust (policy|locomotion)|adversarial (perturbation|training)|torque limit.{0,30}policy"),
    ("tr_wm_model", "roboparty_train", "World models and model-based learning for legged/humanoid",
     r"world model|model-based (rl|reinforcement|policy)|dreamer|latent dynamics|learned dynamics|differentiable simulat|mpc.{0,30}rl|rl.{0,30}mpc"),
    ("tr_benchmarks", "roboparty_train", "Benchmarks, evaluation and reproducibility for humanoid learning",
     r"benchmark.{0,40}(humanoid|locomotion|legged)|(humanoid|locomotion|legged).{0,40}benchmark|evaluation (protocol|metric)|reproducib|"
     r"leaderboard|standardi[sz]ed (test|evaluation)|real-?world evaluation"),
    # --- rpo_description: URDF/MJCF, identification, meshes, digital twin
    ("desc_urdf", "rpo_description", "URDF, MJCF and robot model formats",
     r"\burdf\b|\bmjcf\b|\busd\b|robot description|model description|xacro|kinematic (description|model) (file|format)|"
     r"cad[- ]to[- ]urdf|automatic (urdf|model) generation|robot model (format|conversion)"),
    ("desc_inertial", "rpo_description", "Inertial parameter identification",
     r"inertial parameter|dynamic parameter identification|mass identification|barycentric parameter|physically consistent (inertia|parameter)|"
     r"link (mass|inertia)|base parameter|excitation trajector|dynamic model identification"),
    ("desc_contact", "rpo_description", "Contact, friction and ground models",
     r"contact (model|dynamics|parameter)|friction (cone|model|coefficient)|soft contact|compliant contact|ground reaction|foot[- ]ground|"
     r"coulomb friction|contact simulation|complementarity|restitution"),
    ("desc_mesh", "rpo_description", "Visual and collision meshes, geometry simplification",
     r"collision (mesh|geometry|model)|convex (decomposition|hull)|mesh simplif|visual mesh|signed distance|capsule (approximation|model)|"
     r"geometry (simplif|approximation)|self-collision"),
    ("desc_twin", "rpo_description", "Digital twins and model fidelity",
     r"digital twin|model fidelity|high-fidelity (model|simulation)|real2sim|real-to-sim|reality[- ]aligned|model (calibration|validation|mismatch)|"
     r"gaussian splat|scene reconstruction.{0,30}simulat"),
    ("desc_kin_dyn", "rpo_description", "Kinematics and dynamics libraries",
     r"pinocchio|rbdl|rigid[- ]body dynamics (library|algorithm)|articulated body algorithm|recursive newton|spatial algebra|drake|"
     r"kinematics (library|solver)|inverse kinematics (solver|library)|analytical gradient.{0,30}dynamics"),
    ("desc_flex", "rpo_description", "Flexibility, backlash and actuator-side modelling in the description",
     r"joint flexib|link flexib|elastic joint model|backlash model|armature|rotor inertia model|gear inertia|rotor-?side|transmission model.{0,30}simulat|"
     r"actuator model.{0,30}simulat"),
    # --- roboparty_firmware: embedded, USB2CAN, edge compute
    ("fw_mcu", "roboparty_firmware", "Microcontroller firmware and embedded software",
     r"firmware|microcontroller|\bmcu\b|stm32|embedded (software|system|controller)|bare[- ]metal|freertos|\brtos\b|zephyr|embedded c\+\+|rust.{0,20}embedded"),
    ("fw_foc", "roboparty_firmware", "Motor-control firmware: FOC, current loops, observers",
     r"field[- ]oriented control|\bfoc\b|current loop|sensorless (control|foc|motor)|back-?emf observer|dead[- ]?time|svpwm|space vector|pwm (frequency|timing)|"
     r"inverter control|motor control firmware|simplefoc|odrive|moteus"),
    ("fw_bus", "roboparty_firmware", "CAN, CAN-FD, EtherCAT, USB and serial bridges",
     r"can[- ]?fd|can bus|canopen|ethercat|usb[- ]?(to[- ])?can|usb2can|rs-?485|\bspi\b bus|daisy[- ]chain|fieldbus|bus (arbitration|bandwidth|load)|"
     r"real-?time ethernet|profinet|ethernet/ip|serial communication protocol"),
    ("fw_bootloader", "roboparty_firmware", "Bootloaders, firmware update and provisioning",
     r"bootloader|firmware update|over-the-air|\bdfu\b|secure boot|flash (memory|programming)|provisioning|firmware (versioning|signing)"),
    ("fw_sbc", "roboparty_firmware", "Single-board computers and edge AI compute (OrangePi, RK3588, Jetson)",
     r"orange ?pi|rockchip|rk3588|raspberry pi|jetson|single[- ]board computer|\bsbc\b|edge (computing|ai) (platform|device)|\bnpu\b|embedded (gpu|ai)|"
     r"ai accelerator|onboard computer|compute module|risc-v"),
    ("fw_safety", "roboparty_firmware", "Functional safety and fault handling in firmware",
     r"functional safety|iec 61508|iso 13849|sil ?[1-4]|safety (controller|firmware|monitor)|fault (handling|tolerance|detection)|"
     r"watchdog (timer|firmware)|over-?current protection|undervoltage|thermal shutdown|brown-?out"),
    ("fw_lowlat", "roboparty_firmware", "Low-latency control loops and time-triggered communication",
     r"low-latency (control|communication)|control (loop )?latency|time-triggered|synchronous (control|communication)|jitter.{0,30}control|"
     r"cycle time|kilohertz|khz (control|loop)|latency (compensation|hiding)"),
    ("fw_tinyml", "roboparty_firmware", "On-device ML, quantization and embedded inference",
     r"tinyml|on-device (learning|inference)|int8|quantization[- ]aware|fixed-point|model compression|pruning|distillation.{0,30}(edge|embedded|policy)|"
     r"neural network (on|for) (a )?(microcontroller|mcu|fpga)|fpga"),
    # --- rpo_appearance: shell, covers, industrial design, acceptance
    ("app_shell", "rpo_appearance", "Exterior shell, covers and enclosure design",
     r"exterior (shell|cover)|outer shell|robot (shell|cover|casing|enclosure)|enclosure design|protective (cover|shell)|housing design|body panel|"
     r"3d[- ]print\w* (shell|enclosure|cover)|cosmetic|fairing"),
    ("app_skin", "rpo_appearance", "Soft covers, synthetic skin and padding",
     r"soft (cover|padding|exterior)|synthetic skin|silicone skin|robot skin|foam (padding|cover)|compliant (cover|skin)|textile (cover|skin)|"
     r"clothing for (robots|humanoid)|robot (clothing|garment)|fabric cover|airbag skin|padded (cover|shell|skin)"),
    ("app_design", "rpo_appearance", "Industrial design, aesthetics and form factor",
     r"industrial design|aesthetic|appearance|form factor|human-?like appearance|morphology.{0,30}(appearance|perception)|visual design|"
     r"design language|anthropomorphi[sz]m|robot (look|style|color)"),
    ("app_accept", "rpo_appearance", "Human acceptance, uncanny valley and trust",
     r"uncanny valley|human acceptance|robot acceptance|trust in (robots|humanoid)|perception of (robots|humanoid)|likeability|social acceptance|"
     r"user study.{0,40}(humanoid|robot appearance)|attitudes? toward robots"),
    ("app_face", "rpo_appearance", "Expressive faces, heads, eyes and gaze",
     r"facial expression|robot face|expressive (face|head)|android face|eye gaze|gaze (behavio|control)|lip[- ]sync|head design|emotion expression|"
     r"animatronic"),
    ("app_noise", "rpo_appearance", "Acoustic noise, vibration comfort and light/sound cues",
     r"acoustic noise|noise (reduction|level|emission)|quiet(er)? (actuator|robot|gait)|vibration (isolation|comfort)|sound (design|cue)|led (indicator|light)|"
     r"auditory (cue|display)"),
    ("app_airflow", "rpo_appearance", "Shell airflow, ingress protection and environmental sealing",
     r"airflow|ventilation|ingress protection|\bip ?[56][0-9]\b|waterproof|dustproof|sealed (joint|enclosure)|weather(proof|ing)|water-?resistant"),
    ("app_safety_pad", "rpo_appearance", "Safety skins, pinch-point avoidance and contact-safe exteriors",
     r"pinch[- ]point|finger trap|crush(ing)? hazard|collision (padding|cushion)|contact[- ]safe|safe exterior|rounded (edges|corners)|"
     r"skin for (collision|safety)|proximity (skin|sensing).{0,30}safety"),
    # --- roboparty_navigation: localization, mapping, planning
    ("nav_slam", "roboparty_navigation", "SLAM and LiDAR/visual-inertial odometry",
     r"\bslam\b|lidar[- ]inertial|visual[- ]inertial|\bvio\b|\blio\b|odometry|loop closure|fast-?lio|lio-sam|orb-?slam|factor graph|pose graph|"
     r"point cloud registration|gaussian splatting slam"),
    ("nav_loc", "rpo_navigation_loc", "Localization on a known map and relocalization",
     r"relocali[sz]ation|global localization|monte carlo localization|\bamcl\b|place recognition|map[- ]based localization|kidnapped|"
     r"visual localization|scan matching|map matching|localization (accuracy|failure)"),
    ("nav_map", "roboparty_navigation", "Mapping: occupancy, elevation, semantic and traversability maps",
     r"occupancy (grid|map)|elevation mapping|traversability|costmap|semantic map|voxel map|esdf|tsdf|octomap|2\.5d map|height map|"
     r"terrain map|map representation|mapping (framework|system)"),
    ("nav_plan", "roboparty_navigation", "Global and local path planning",
     r"path planning|motion planning|trajectory planning|a\*|rrt\*?|sampling-based plan|local planner|dynamic window|model predictive (path|navigation)|"
     r"obstacle avoidance|collision[- ]free (path|trajectory)|reactive navigation"),
    ("nav_footstep", "roboparty_navigation", "Footstep and contact planning for legged bases",
     r"footstep (planning|plan|placement|selection)|contact planning|foothold|stepping stones|gait transition|contact[- ]implicit|"
     r"legged (navigation|planning)|humanoid (navigation|footstep)|walkable (surface|region)|stair (detection|planning)"),
    ("nav_terrain", "roboparty_navigation", "Terrain perception and stairs for legged/humanoid robots",
     r"terrain (classification|estimation|perception|segmentation)|stair (detection|recognition|perception)|ground segmentation|slope estimation|"
     r"step detection|curb|plane segmentation|traversable (region|area)|legged perception"),
    ("nav_semantic", "roboparty_navigation", "Semantic, language and goal-conditioned navigation",
     r"vision-language navigation|\bvln\b|object[- ]goal navigation|semantic navigation|language[- ]guided navigation|embodied navigation|"
     r"navigation foundation model|instruction[- ]following navigation|zero-shot navigation"),
    ("nav_fusion", "roboparty_navigation", "Multi-sensor fusion, calibration and time alignment for navigation",
     r"sensor fusion|lidar[- ]camera (calibration|fusion)|extrinsic calibration|multi-sensor|time (offset|alignment).{0,30}sensor|"
     r"gnss|rtk|uwb|wheel odometry|ground[- ]truth localization"),
    ("nav_longterm", "roboparty_navigation", "Long-term autonomy, multi-floor and dynamic environments",
     r"long-term (autonomy|navigation|mapping)|lifelong (mapping|navigation)|dynamic environment|multi-floor|elevator|crowd navigation|"
     r"social navigation|human-?aware navigation|pedestrian"),
    # --- roboparty_xr_teleop: XR, retargeting, haptics, latency, data collection
    ("xr_vr", "roboparty_xr_teleop", "XR/VR/AR interfaces for robot teleoperation",
     r"virtual reality|\bvr\b|augmented reality|\bar\b headset|extended reality|\bxr\b|head-?mounted display|\bhmd\b|quest ?[23]|apple vision pro|hololens|"
     r"immersive (teleoperation|interface)|mixed reality"),
    ("xr_retarget", "roboparty_xr_teleop", "Human-to-humanoid motion retargeting for teleoperation",
     r"retarget\w*|whole-body teleoperation|humanoid teleoperation|motion mapping|human-to-humanoid|pose (mapping|tracking).{0,30}teleop|"
     r"teleoperat\w+.{0,40}humanoid|humanoid.{0,40}teleoperat\w+|inverse kinematics.{0,30}teleop"),
    ("xr_hand_track", "roboparty_xr_teleop", "Hand and body tracking: gloves, mocap, vision",
     r"hand tracking|hand pose estimation|data glove|exoskeleton glove|motion capture|mocap|body tracking|full-body tracking|"
     r"inertial mocap|vision-based (hand|body) tracking|mediapipe|smpl"),
    ("xr_haptic", "roboparty_xr_teleop", "Haptic feedback and force reflection",
     r"haptic (feedback|device|interface|teleoperation)|force reflection|force feedback|bilateral teleoperation|kinesthetic|vibrotactile|tactile feedback|"
     r"haptic glove|wearable haptic"),
    ("xr_latency", "roboparty_xr_teleop", "Network latency, streaming and remote operation",
     r"latency (compensation|hiding)|network (delay|latency)|time delay|webrtc|5g|video streaming|remote (operation|control)|telepresence|"
     r"predictive display|delayed teleoperation|bandwidth-?limited|packet loss"),
    ("xr_shared", "roboparty_xr_teleop", "Shared autonomy, assisted teleoperation and operator workload",
     r"shared autonomy|shared control|assisted teleoperation|semi-?autonomous|operator workload|cognitive load|intent (prediction|recognition)|"
     r"blended control|human-in-the-loop teleop|supervisory control"),
    ("xr_data", "roboparty_xr_teleop", "Teleoperation for data collection and imitation learning",
     r"teleoperation.{0,40}(data collection|demonstration|imitation)|(data collection|demonstration).{0,40}teleoperat|low-cost teleoperation|"
     r"\baloha\b|\bumi\b|universal manipulation interface|open-?teach|opentv|bunny-?vision|humanplus|omnih2o|exbody|twist|teleop (system|framework)"),
    ("xr_safety", "roboparty_xr_teleop", "Safety, stability and constraint handling during teleoperation",
     r"safe teleoperation|teleoperation safety|balance during teleoperation|stability.{0,30}teleop|joint limit.{0,30}teleop|self-collision.{0,30}teleop|"
     r"operator error|teleoperat\w+ (failure|fault)|remote (safety|fall)"),
    ("xr_avatar", "roboparty_xr_teleop", "Avatar robots, telexistence and embodied remote presence",
     r"avatar robot|telexistence|telepresence robot|embodiment (illusion|transfer)|sense of (embodiment|agency)|remote presence|ana avatar|avatar xprize"),
    # --- cross-cutting: standards, platforms, benchmarks of whole robots
    ("x_standards", "cross-cutting", "Safety standards, regulation and certification",
     r"iso 13482|iso 10218|iso/ts 15066|iec 61508|iso 12100|safety standard|(safety|functional safety|robot|humanoid) certification|regulat\w+ (of|for) (robots|humanoid)|robot risk assessment|"
     r"machinery directive|ce marking|ul 3300|a3 r15"),
    ("x_system_eval", "cross-cutting", "Whole-robot evaluation: efficiency, robustness, cost of transport",
     r"cost of transport|energy efficiency of (the )?(robot|humanoid)|endurance test|reliability test|mean time between failure|\bmtbf\b|"
     r"field trial|long-duration (test|deployment)|robustness evaluation"),
    ("x_open_source", "cross-cutting", "Open-source robot projects and reproducible hardware",
     r"open-?source (robot|humanoid|hardware|platform)|open hardware|reproducible (robot|hardware)|publicly available (design|cad)|"
     r"low-cost (open|research) platform|research platform for (humanoid|legged|robot)"),
]

# Groups whose subfields use generic words ("encoder", "efficiency") must also mention an actuator-type thing, as in
# actuator_map.CORE, otherwise neural-network encoders and unrelated efficiency papers fill them.
GATES = {"rpo_hardware: actuators": (
    r"actuator|actuation|\bmotors?\b|gearbox|gear train|reducer|transmission|drivetrain|joint module|joint design|artificial muscle|"
    r"tendon|servo|exoskeleton|prosthe|torque (density|control|sens)|hydraulic|pneumatic|\bseas?\b|variable stiffness|quasi-direct|"
    r"direct[- ]drive|harmonic drive|strain wave")}

# Fix a typo-prone group name used above so every navigation subfield lands in one group.
SUBFIELDS = [(i, "roboparty_navigation" if g == "rpo_navigation_loc" else g, lab, rx) for i, g, lab, rx in SUBFIELDS]

_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
