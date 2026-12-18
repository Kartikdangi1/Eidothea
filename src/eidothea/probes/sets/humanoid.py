"""Humanoid robots: whole-body control, loco-manipulation, foundation models, teleoperation, real-world RL, simulation.

Probes for ``eidothea scan-arxiv-recent --set humanoid`` or ``scan-arxiv-topics --set humanoid``. For a
map of the whole humanoid literature, by the parts a team builds, see ``taxonomy/humanoid_taxonomy.py``
and ``eidothea robot-map``.
"""

from eidothea.probes.sets.robot_learning import THEMES, TRENDS  # noqa: F401  (same scoring as robot learning)

# Proceedings and journals ``eidothea build humanoid`` scans completely (``eidothea venues list``).
VENUES = ("corl-2024", "rss-2024", "icra-2025")

PROBES: dict[str, str] = {
    "humanoid_whole_body_control_motion_tracking": '((abs:"humanoid") AND (abs:"whole-body" OR abs:"motion tracking" OR abs:"locomotion") AND (abs:"reinforcement learning" OR abs:"policy"))',
    "humanoid_loco_manipulation_manipulation": '((abs:"humanoid") AND (abs:"manipulation" OR abs:"loco-manipulation" OR abs:"dexterous" OR abs:"bimanual"))',
    "humanoid_vla_foundation_hierarchical": '((abs:"humanoid") AND (abs:"vision-language-action" OR abs:"foundation model" OR abs:"hierarchical" OR abs:"VLA"))',
    "humanoid_teleoperation_data_imitation": '((abs:"humanoid") AND (abs:"teleoperation" OR abs:"imitation learning" OR abs:"demonstration" OR abs:"egocentric"))',
    "humanoid_real_world_rl_human_in_the_loop": '((abs:"humanoid") AND (abs:"real-world" OR abs:"human-in-the-loop" OR abs:"intervention" OR abs:"post-training" OR abs:"fine-tuning") AND (abs:"reinforcement learning" OR abs:"RL"))',
    "humanoid_sim_platform_benchmark_sim2real": '((abs:"humanoid") AND (abs:"benchmark" OR abs:"simulation" OR abs:"sim-to-real" OR abs:"MuJoCo" OR abs:"Isaac"))',
    "humanoid_flow_diffusion_action_chunk_policy": '((abs:"humanoid") AND (abs:"diffusion" OR abs:"flow matching" OR abs:"action chunk"))',
}
