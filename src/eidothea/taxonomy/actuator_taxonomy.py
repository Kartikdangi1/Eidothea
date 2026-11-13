"""Taxonomy of actuator and joint-drive research, for tagging papers by title + abstract.

Same contract as ``robotics_taxonomy.py`` (``SUBFIELDS``, ``tag``, ``tag_title``), so it plugs into
``analyze_robotics_sweep.py --taxonomy actuator_taxonomy`` and into ``actuator_map.py``. Each entry is
``(id, group, label, regex)``; a paper can carry many tags. The regexes are broad (recall over
precision): a triage aid for counting and for choosing what to read, not a classifier.

The groups follow the design decisions of a humanoid joint, in the order they are taken:
A principle -> B transmission -> C compliance -> D motor and materials -> E sensing and drive
electronics -> F system level (how the pieces are combined, modelled and learned against).
"""

# ruff: noqa: E501  (regex tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. actuation principle
    ("elec_motor", "A principle", "Electric motors for robot joints (BLDC, PMSM, frameless)",
     r"brushless|\bbldc\b|\bpmsm\b|permanent[- ]magnet (synchronous|motor)|frameless motor|outer[- ]rotor|"
     r"torque motor|servo motor|motor constant|torque density|joint motor|robot(ic)? joint module|"
     r"actuator module|integrated (joint|actuator)"),
    ("axial_flux", "A principle", "Axial-flux and novel motor topologies",
     r"axial[- ]flux|transverse[- ]flux|flux[- ]switching|switched reluctance|vernier|halbach|"
     r"dual[- ]rotor|pancake motor|fractional[- ]slot|concentrated winding|hairpin"),
    ("hydraulic", "A principle", "Hydraulic and electro-hydrostatic actuation",
     r"hydraulic|electro-?hydrostatic|\beha\b|hydrostatic|servo[- ]?valve|pump[- ]controlled|"
     r"fluid power"),
    ("pneumatic", "A principle", "Pneumatic actuators and McKibben muscles",
     r"pneumatic|mckibben|pleated|fluidic (muscle|actuator)|air muscle|vacuum[- ]driven|"
     r"inflatable actuator"),
    ("artificial_muscle", "A principle", "Artificial muscles (electrostatic, dielectric, coiled, SMA)",
     r"artificial muscle|dielectric elastomer|\bdea\b|\bhasel|peano|electrohydraulic|electro-?static (actuator|film|clutch)|"
     r"twisted[- ](and[- ])?coiled|coiled polymer|shape[- ]memory|\bsma\b|ionic polymer|liquid crystal elastomer|"
     r"electroactive|electro-?ribbon|myofiber|muscle[- ]like actuator|electrostrict"),
    ("piezo", "A principle", "Piezoelectric, ultrasonic and magnetostrictive drives",
     r"piezo|ultrasonic motor|magnetostrict|voice coil|inchworm|stick[- ]slip"),
    ("biohybrid", "A principle", "Biohybrid and living-muscle actuators",
     r"biohybrid|bio-hybrid|muscle tissue|engineered muscle|cultured muscle|myotube|living muscle|"
     r"skeletal muscle (tissue|actuator|cell)"),
    ("magnetic_micro", "A principle", "Magnetic, thermal and light-driven (micro) actuators",
     r"magnetic (actuat|soft|micro|field-driven)|magnetically (actuated|driven)|photo-?thermal|"
     r"light-driven|thermally (actuated|driven)|electrothermal|phase[- ]change actuator|"
     r"hydrogel actuator|jamming"),
    # --- B. transmission
    ("planetary", "B transmission", "Planetary gearboxes and low-ratio quasi-direct drive",
     r"planetary (gear|reduc|transmission|stage)|quasi[- ]direct[- ]drive|\bqdd\b|direct[- ]drive|"
     r"low (gear )?ratio|proprioceptive actuator|back-?drivab|transparen\w+ (of )?(the )?actuator|"
     r"mini cheetah actuator"),
    ("strain_wave", "B transmission", "Strain-wave (harmonic) drives",
     r"strain[- ]wave|harmonic (drive|gear|reducer)|flexspline|wave generator|circular spline|"
     r"harmonic reducer"),
    ("cycloidal", "B transmission", "Cycloidal, orbital and compound gear trains",
     r"cycloid|\brv reducer|wolfrom|compound planetary|nutating|orbital (gear|drive)|differential (gear|drive)|"
     r"epicyclic|two-stage (gear|planetary)|high[- ]ratio (gear|transmission)"),
    ("screw", "B transmission", "Ball and roller screws, linear actuators",
     r"roller[- ]screw|ball[- ]screw|lead[- ]screw|linear actuator|linear joint|linear electric|"
     r"screw (drive|actuator|transmission)|rack and pinion"),
    ("cable", "B transmission", "Tendon, cable, capstan and belt drives",
     r"tendon[- ]driven|cable[- ]driven|capstan|bowden|cable[- ]?(transmission|drive)|belt[- ]drive|"
     r"timing belt|tendon routing|tendon transmission|wire[- ]driven|dyneema|synthetic rope"),
    ("parallel_mech", "B transmission", "Linkages, parallel and variable-ratio mechanisms",
     r"four-?bar|parallel (mechanism|linkage|kinematic)|linkage[- ]driven|variable (transmission|mechanical advantage|ratio)|"
     r"continuously variable|\bcvt\b|two-speed|multi-?speed|gear shift|nonlinear transmission|"
     r"cam mechanism|differential mechanism|spherical (parallel|joint|wrist)"),
    ("magnetic_gear", "B transmission", "Magnetic gears and contactless transmissions",
     r"magnetic gear|pseudo[- ]direct[- ]drive|magnetically geared|magnetic transmission|eddy[- ]current (brake|coupl)"),
    # --- C. compliance, energy storage and protection
    ("sea", "C compliance", "Series elastic actuators",
     r"series[- ]elastic|elastic actuator|spring[- ]loaded actuator|torsion(al)? spring|"
     r"force[- ]controlled actuator|elastic element"),
    ("vsa", "C compliance", "Variable stiffness and variable impedance actuators",
     r"variable[- ]stiffness|variable impedance|\bvsa\b|\bvia\b actuator|antagonistic|maccepa|"
     r"stiffness adjust|adjustable (stiffness|compliance)|tunable stiffness"),
    ("pea", "C compliance", "Parallel elasticity, energy storage and recovery",
     r"parallel[- ]elastic|energy (storage|recovery|recycling|harvest)|regenerat|spring (mechanism|assist)|"
     r"gravity compensation|elastic energy|catapult|latch|power amplif|clutch(ed)? (spring|elastic)"),
    ("clutch_brake", "C compliance", "Clutches, brakes and torque limiters",
     r"\bclutch|\bbrake|torque limiter|overload protect|safety clutch|friction brake|electro-?permanent|"
     r"lockable|locking mechanism|non-back-?drivab|self-lock"),
    ("impact", "C compliance", "Impact, shock and fall robustness of joints",
     r"impact (resist|mitigation|robust|tolerant|force)|shock (load|absorb|tolerant)|collision (tolerant|robust)|"
     r"fall(ing)? (damage|protect|robust)|drop test|stiction"),
    # --- D. motor, thermal and materials
    ("thermal", "D motor and materials", "Thermal limits, cooling and overload",
     r"thermal (model|management|limit|network|derating|behavio)|temperature (rise|estimation|model)|overheat|"
     r"winding temperature|heat (sink|dissipation|pipe)|liquid[- ]cool|water[- ]cool|oil[- ]cool|cooling|"
     r"duty cycle|continuous torque|thermal protection"),
    ("magnet_material", "D motor and materials", "Magnets, steels, windings and electromagnetic materials",
     r"neodymium|ndfeb|rare[- ]earth|dysprosium|ferrite magnet|lamination|silicon steel|cobalt[- ]iron|"
     r"soft magnetic|iron loss|core loss|eddy[- ]current loss|litz|copper (fill|loss|winding)|slot fill|"
     r"magnet (segment|grade|demagnet)"),
    ("structural_mat", "D motor and materials", "Structural materials, additive manufacturing and gear materials",
     r"carbon[- ]fiber|cfrp|titanium|magnesium alloy|aluminum alloy|aluminium alloy|additive manufactur|"
     r"3d[- ]print|metal printing|selective laser|topology optimi|lattice|gear material|case[- ]harden|"
     r"peek|polymer gear|plastic gear|lightweight (structure|design|material)"),
    ("tribology", "D motor and materials", "Lubrication, wear, fatigue and reliability",
     r"lubricat|grease|wear (of|rate|model|test)|fatigue (life|failure|crack)|tribolog|backlash|reliab\w+ (of|test)|"
     r"lifetime|remaining useful life|predictive maintenance|fault (diagnos|detect)|bearing (fault|failure|life)|"
     r"gear (fault|failure|tooth)"),
    ("motor_design", "D motor and materials", "Electromagnetic design, optimisation and sizing",
     r"motor design|design optimi\w+ of (a )?(motor|actuator)|finite element|\bfea\b|slot[- ]pole|cogging|torque ripple|"
     r"winding (design|factor)|airgap|air[- ]gap|magnetic circuit|actuator (sizing|selection|design)|"
     r"gear ratio (selection|optimi)|optimal gear ratio|reflected inertia|power density|specific torque|"
     r"torque[- ]to[- ]weight|figure of merit"),
    # --- E. sensing and drive electronics
    ("torque_sense", "E sensing and drive", "Joint torque and force sensing",
     r"joint torque (sens|measure|estimat)|torque sensor|strain gauge|strain-gauge|flexure|load cell|"
     r"force sensing|sensorless (torque|force)|torque estimation|current[- ]based (torque|force)|"
     r"deflection[- ]based|spring deflection"),
    ("encoder", "E sensing and drive", "Encoders, position sensing and calibration of joints",
     r"encoder|resolver|hall[- ]effect|absolute position sens|magnetic (encoder|position)|inductive (encoder|position)|"
     r"dual[- ]encoder|joint (angle|position) sens|eccentric\w* (error|compens)|angle sensor"),
    ("driver_fet", "E sensing and drive", "Motor drives, inverters and wide-bandgap power electronics",
     r"inverter|motor drive|motor driver|\bgan\b|\bsic\b|wide[- ]bandgap|\bmosfet|gate driver|dc[- ]link|"
     r"pwm|power electronics|bus voltage|48 ?v|high[- ]voltage (bus|drive)|field[- ]oriented|\bfoc\b|"
     r"regenerative braking|battery"),
    ("fieldbus", "E sensing and drive", "Communication, bandwidth and joint-level control loops",
     r"ethercat|can[- ]?fd|\bcan bus|fieldbus|control bandwidth|current loop|torque loop|torque control bandwidth|"
     r"cascaded control|latency (of|in) (the )?(actuator|motor)|high[- ]bandwidth (control|actuat)|"
     r"embedded (controller|firmware)|servo drive"),
    # --- F. system level
    ("humanoid_act", "F system", "Humanoid and legged joint actuators",
     r"humanoid.{0,60}actuator|actuator.{0,60}humanoid|legged.{0,60}actuator|actuator.{0,60}(leg|knee|ankle|hip)|"
     r"knee (joint|actuator)|ankle (joint|actuator)|hip (joint|actuator)|leg actuator|humanoid joint|biped.{0,40}actuator|"
     r"actuator.{0,40}(biped|quadruped)|joint (design|module).{0,40}(humanoid|legged)"),
    ("hand_act", "F system", "Hand, finger and gripper actuation",
     r"(hand|finger|gripper|fingertip).{0,60}(actuator|actuation|tendon|motor)|(actuator|actuation).{0,60}(hand|finger|gripper)|"
     r"underactuated (hand|gripper|finger)|dexterous hand design|forearm actuat|remote actuation"),
    ("arm_act", "F system", "Arm, shoulder and wrist actuation",
     r"(arm|shoulder|elbow|wrist|manipulator).{0,60}(actuator design|joint design|actuation|joint module)|"
     r"lightweight arm|low-cost arm|cobot joint|collaborative robot joint|robot arm design|manipulator design"),
    ("bio_actuation", "F system", "Human-inspired and musculoskeletal actuation",
     r"musculoskeletal (robot|humanoid)|muscle[- ]tendon|biarticular|bi-articular|human[- ]like (actuat|joint|muscle)|"
     r"bio-?inspired (actuat|joint|muscle)|muscle (model|synerg|actuat)|hill-type|tendon (stiffness|elasticity)|"
     r"anthropomorphic (arm|leg|joint)|human muscle|biological muscle|muscle fib"),
    ("efficiency", "F system", "Energy efficiency, cost of transport and power budget",
     r"cost of transport|energy[- ]efficien|power consumption|energy consumption|efficiency map|"
     r"energy (budget|cost|use)|battery life|operating time|negative work|electrical power|mechanical power|"
     r"efficien\w+ of (the )?(actuator|motor|gear)"),
    ("actuator_model", "F system", "Actuator models, system identification and sim-to-real gaps",
     r"actuator (model|dynamics|network|identification|friction|saturation|delay|limit)|motor model|"
     r"friction (model|compens|identif)|torque[- ]speed|speed[- ]torque|torque[- ]velocity|back-?emf|"
     r"actuator (gap|mismatch)|armature|joint friction|drivetrain|gearbox model|"
     r"torque saturation|power limit"),
    ("codesign", "F system", "Co-design of actuator, morphology and policy",
     r"co-?design|co-?optimi|morphology optimi|joint optimi\w+ of (the )?(hardware|actuator)|hardware[- ]software co|"
     r"design space|differentiable (design|morpholog)|automated design|generative design|evolutionary design|"
     r"hardware optimi|actuator co"),
    ("safety_phri", "F system", "Safety, intrinsic compliance and physical human-robot interaction",
     r"physical human[- ]robot|\bphri\b|intrinsically safe|inherently safe|human-safe|safe actuation|"
     r"collision safety|injury|biomechanical limit|iso/ts 15066|iso 10218|power and force limit"),
    ("open_hw", "F system", "Low-cost, open-source and manufacturable actuators",
     r"low-cost (actuator|robot|arm|humanoid|joint)|open-source (actuator|hardware|robot|humanoid|design)|"
     r"affordable (actuator|robot|humanoid)|off-the-shelf (motor|actuator|component)|cots|"
     r"manufactur\w+ (cost|of (the )?actuator)|bill of materials|mass production|modular actuator|"
     r"reproducible hardware"),
    ("exo_act", "F system", "Exoskeleton, prosthesis and wearable actuation",
     r"exoskeleton.{0,60}(actuator|actuation|motor|series elastic)|prosthe\w+.{0,60}(actuator|actuation|motor)|"
     r"(actuator|actuation).{0,60}(exoskeleton|prosthe|orthosis)|powered (ankle|knee|prosthe|orthosis)|"
     r"soft exosuit|wearable actuator|supernumerary"),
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
