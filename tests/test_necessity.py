import pytest

from vtf.make_dataset import build
from vtf.necessity import localization_report, occlusion_report, prior_baseline


@pytest.fixture(scope="module")
def small_set():
    tasks, _ = build([0.5], per_cell=3, seed=41)
    return tasks


def test_a_constant_guess_never_gets_a_pair_right(small_set):
    for qtype, row in prior_baseline(small_set).items():
        assert row["pair_accuracy"] == 0.0, qtype


def test_hiding_the_edit_doors_makes_every_answer_undetermined(small_set):
    for qtype, row in occlusion_report(small_set).items():
        assert row["undetermined_when_evidence_hidden"] == 1.0, qtype


@pytest.mark.parametrize("style", ["cad", "sketch", "scan", "photo"])
def test_twins_become_pixel_identical_when_evidence_is_hidden(small_set, style):
    row = localization_report(small_set, styles=[style], limit=4)[style]
    assert row["pixel_identical_after_occlusion"] == row["pairs"]
    assert row["images_differ_before"] == row["pairs"]
