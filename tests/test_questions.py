import pytest

from vtf.grade import grade, parse
from vtf.make_dataset import build
from vtf.questions import QTYPES, describe_edit, make_pair, solve
from vtf.tasks import Task


@pytest.fixture(scope="module")
def dataset():
    tasks, _ = build([0.2, 0.5, 0.9], per_cell=6, seed=3)
    return tasks


def test_every_cell_is_filled(dataset):
    assert len(dataset) == 3 * len(QTYPES) * 6 * 2


def test_stored_answers_match_a_fresh_oracle_run(dataset):
    for t in dataset:
        assert solve(t.spec, t.qtype) == t.answer


def test_twins_only_touch_doors_and_flip_the_answer(dataset):
    pairs = {}
    for t in dataset:
        pairs.setdefault(t.pair_id, {})[t.role] = t
    for pair in pairs.values():
        base, twin = pair["base"], pair["twin"]
        assert base.answer != twin.answer
        assert describe_edit(base.spec, twin.spec) == twin.edit
        assert twin.edit["state_changes"] or twin.edit["width_changes"]


def test_yes_no_questions_are_perfectly_balanced(dataset):
    for qtype in ("reach", "accessible"):
        answers = [t.answer for t in dataset if t.qtype == qtype]
        assert answers.count("yes") == answers.count("no")


def test_generation_is_deterministic():
    a = make_pair("nearest", 4242, 0.5)
    b = make_pair("nearest", 4242, 0.5)
    assert (a is None) == (b is None)
    if a:
        assert [t.model_dump() for t in a] == [t.model_dump() for t in b]


def test_tasks_survive_json(dataset):
    t = dataset[0]
    assert Task.model_validate_json(t.model_dump_json()) == t


@pytest.mark.parametrize("text,kind,expected", [
    ("Walking through...\nAnswer: Yes, via the corridor", "yes_no", "yes"),
    ("No way out.\nAnswer: no", "yes_no", "no"),
    ("Answer: exit b", "exit", "Exit B"),
    ("Answer: C", "exit", "Exit C"),
    ("Answer: three doors", "count", "3"),
    ("Answer: 2", "count", "2"),
    ("I cannot tell", "count", None),
])
def test_parsing(text, kind, expected):
    assert parse(text, kind) == expected
