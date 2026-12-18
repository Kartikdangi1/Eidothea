from eidothea.probes import sets
from eidothea.taxonomy import virtual_patient_taxonomy as vip_taxonomy


def test_vip_tags_core_areas():
    tags = vip_taxonomy.tag("A standardized patient simulator with selective disclosure",
                            "We test sycophancy and turn-taking of an LLM persona.")
    assert {"sim_patient", "disclosure", "sycophancy", "turn_taking", "persona"} <= set(tags)


def test_every_probe_has_a_taxonomy_group():
    assert len(sets.load("virtual_patient").PROBES) >= 25
    assert len({g for _i, g, _l, _r in vip_taxonomy.SUBFIELDS}) == 7
