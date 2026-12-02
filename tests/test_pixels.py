import pytest

from vtf.make_dataset import build
from vtf.pixels import read_plan
from vtf.render import RenderConfig, render_clean
from vtf.generate import PlanConfig, build_plan
from vtf.validate import check_dataset


@pytest.fixture(scope="module")
def fresh_tasks():
    tasks, _ = build([0.2, 0.6, 0.9], per_cell=3, seed=21)
    return tasks


def test_pixels_alone_reproduce_every_oracle_answer(fresh_tasks):
    results = check_dataset(fresh_tasks)
    misses = [r for r in results if not r["ok"]]
    assert not misses, misses[:3]


def test_furniture_does_not_fool_the_reader(fresh_tasks):
    results = check_dataset(fresh_tasks[:24], clutter=0.7)
    assert all(r["ok"] for r in results)


@pytest.mark.parametrize("seed", range(10))
def test_every_door_in_the_image_is_found_with_the_right_width(seed):
    spec = build_plan(PlanConfig(seed=seed, exits=3))
    reading = read_plan(render_clean(spec, px_per_m=48))
    assert len(reading.doors) == len(spec.doors)
    seen = sorted(round(d.width, 1) for d in reading.doors)
    true = sorted(round(d.width, 1) for d in spec.doors)
    assert seen == true
