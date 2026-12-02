from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vtf.analyze import breakdown, headline, load_results, taxonomy
from vtf.dashboard import figure_dataset, figure_degradation, figure_grouped, figure_headline, figure_taxonomy, findings
from vtf.necessity import prior_baseline
from vtf.tasks import Task

DEMO = "results_demo"
APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(scope="module")
def demo():
    return load_results(DEMO)


def fresh():
    return AppTest.from_file(APP, default_timeout=120).run()


def test_app_starts_without_errors():
    at = fresh()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Overview", "Degradation", "Necessity", "Failures", "Dataset & validation"]
    assert any(w.value.startswith("These results include simulated") for w in at.warning)


def test_filtering_to_one_model_still_renders():
    at = fresh()
    models = at.sidebar.multiselect[0]
    models.set_value([models.options[0]]).run()
    assert not at.exception
    assert next(m for m in at.metric if m.label == "Models").value == "1"


def test_empty_filter_selection_is_handled():
    at = fresh()
    at.sidebar.multiselect[2].set_value(["reach"]).run()
    assert not at.exception


def test_failure_inspector_draws_the_plan_and_shows_the_response():
    at = fresh()
    assert not at.exception
    inspectors = [s for s in at.selectbox if s.label == "Inspect"]
    assert inspectors, "failure inspector should be present when models make mistakes"
    inspectors[0].select(inspectors[0].options[1]).run()
    assert not at.exception


def test_pair_explorer_switches_style():
    at = fresh()
    style = next(s for s in at.selectbox if s.label == "Style")
    style.select("photo").run()
    assert not at.exception


def test_missing_results_folder_shows_guidance_and_the_dataset():
    at = fresh()
    at.sidebar.text_input[0].set_value("no_such_folder").run()
    assert not at.exception
    assert any("No results yet" in i.value for i in at.info)
    assert any(m.label == "Counterfactual pairs" for m in at.metric)


def test_figures_build_from_real_results(demo):
    head = headline(demo)
    assert len(figure_headline(head, 0.4).data) == demo["model"].nunique()
    assert len(figure_degradation(demo, "task", ["reach", "count"]).data) > 0
    assert len(figure_grouped(breakdown(demo, ["qtype"]), "qtype", "task_acc", "task accuracy").data) > 0
    assert len(figure_taxonomy(taxonomy(demo).groupby(["model", "mistake"])["count"].sum().reset_index()).data) > 0


def test_findings_mention_the_pair_gap(demo):
    notes = findings(demo, headline(demo))
    assert any("Pair accuracy is the harder test" in n for n in notes)


def test_dataset_figures_build():
    with open("data/tasks.jsonl") as f:
        tasks = {t.id: t for t in (Task.model_validate_json(l) for l in f if l.strip())}
    levels, answers = figure_dataset(tasks)
    assert len(levels.data) == 4 and len(answers.data) == 4
