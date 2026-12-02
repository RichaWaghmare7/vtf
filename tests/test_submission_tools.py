import json

from vtf.export import export_pairs, spread
from vtf.run_all import plan, run_step
from vtf.make_dataset import build
import argparse


def test_spread_picks_evenly_and_handles_short_lists():
    assert spread([1, 2, 3, 4, 5], 2) == [1, 5]
    assert spread([1, 2], 5) == [1, 2]


def test_exported_pairs_are_inspectable_and_validated(tmp_path):
    tasks, _ = build([0.3, 0.8], per_cell=2, seed=71)
    path = tmp_path / "tasks.jsonl"
    path.write_text("\n".join(t.model_dump_json() for t in tasks) + "\n")
    count = export_pairs(path, tmp_path / "samples", per_type=1, px=16)
    assert count == 4
    folder = next(p for p in (tmp_path / "samples").iterdir() if p.is_dir())
    record = json.loads((folder / "pair.json").read_text())
    assert (folder / "base.png").exists() and (folder / "twin.png").exists()
    assert record["base"]["pixel_reader_agrees"] and record["twin"]["pixel_reader_agrees"]
    assert record["base"]["correct_answer"] != record["twin"]["correct_answer"]


def test_step_runner_records_failures_and_logs(tmp_path):
    good = run_step("good", ["json.tool", "--help"], tmp_path)
    bad = run_step("bad", ["no_such_module_anywhere"], tmp_path)
    assert good["ok"] and not bad["ok"]
    assert (tmp_path / "bad.log").read_text().startswith("$ python -m no_such_module_anywhere")


def test_plan_sizes_the_audit_by_flag():
    quick = dict(plan(argparse.Namespace(fast=True, full=False, skip_tests=True)))
    full = dict(plan(argparse.Namespace(fast=False, full=True, skip_tests=False)))
    assert "tests" not in quick and "tests" in full
    assert quick["audit_dataset"][quick["audit_dataset"].index("--per-cell") + 1] == "4"
    assert full["audit_dataset"][full["audit_dataset"].index("--per-cell") + 1] == "12"
