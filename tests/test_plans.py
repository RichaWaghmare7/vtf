import pytest

from vtf import PlanConfig, build_plan, can_escape
from vtf.spec import FloorPlanSpec


@pytest.mark.parametrize("seed", range(300))
def test_every_plan_has_a_way_out(seed):
    spec = build_plan(PlanConfig(seed=seed, exits=3))
    assert can_escape(spec)
    assert len(spec.rooms) >= 5


def test_same_seed_same_plan():
    a = build_plan(PlanConfig(seed=7))
    b = build_plan(PlanConfig(seed=7))
    assert a.model_dump() == b.model_dump()


def test_spec_survives_a_json_round_trip():
    spec = build_plan(PlanConfig(seed=11))
    assert FloorPlanSpec.model_validate_json(spec.model_dump_json()) == spec
