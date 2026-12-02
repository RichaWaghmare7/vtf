import asyncio
import json

import httpx
import pytest

from vtf.analyze import headline, load_results, pair_frame, wilson
from vtf.evaluate import plan_jobs, run
from vtf.grade import parse
from vtf.make_dataset import build
from vtf.models import (AnthropicClient, GoogleClient, MockClient, ModelError, OpenAIClient, OpenRouterClient,
                        Request, make_client)
from vtf.grade import prompt_for
from vtf.necessity import edit_door_ids, group_by_pair
from vtf.taxonomy import classify_error


@pytest.fixture(scope="module")
def tasks():
    built, _ = build([0.3, 0.8], per_cell=2, seed=61)
    return built


def evaluate(policy, tasks, folder, conditions=("image", "blind", "occluded")):
    edits = {pid: edit_door_ids(p) for pid, p in group_by_pair(tasks).items()}
    jobs = plan_jobs(tasks, conditions, ["cad"], 0.0, 0.0)
    path = folder / f"{policy.replace(':', '_')}.jsonl"
    return asyncio.run(run(MockClient(policy), jobs, path, edits, concurrency=4, px=16)), path


def test_unknown_is_recognised_and_never_correct():
    assert parse("hmm\nAnswer: unknown", "yes_no") == "unknown"
    assert parse("Answer: the plan is insufficient", "count") == "unknown"


def test_ideal_model_is_perfect_and_abstains_without_evidence(tasks, tmp_path):
    evaluate("ideal", tasks, tmp_path)
    head = headline(load_results(tmp_path))
    row = lambda c: head[head["condition"] == c].iloc[0]
    assert row("image").task_acc == 1.0 and row("image").pair_acc == 1.0
    assert row("occluded").abstain == 1.0 and row("blind").abstain == 1.0


def test_constant_guesser_scores_zero_on_pairs(tasks, tmp_path):
    evaluate("prior", tasks, tmp_path, conditions=("image",))
    pairs = pair_frame(load_results(tmp_path))
    assert not pairs["correct"].any()


def test_a_finished_run_is_not_repeated(tasks, tmp_path):
    (first, _), path = evaluate("ideal", tasks, tmp_path, conditions=("image",))
    (again, _), _ = evaluate("ideal", tasks, tmp_path, conditions=("image",))
    assert first == len(tasks) and again == 0
    assert len(path.read_text().splitlines()) == first


def test_mistakes_are_classified_from_the_spec(tasks):
    reach = next(t for t in tasks if t.qtype == "reach" and t.answer == "no")
    assert classify_error(reach, "yes") == "ignored a blocked or locked door"
    count = next(t for t in tasks if t.qtype == "count")
    assert classify_error(count, str(int(count.answer) + 1)) == "overcounted doors (off by one)"
    nearest = next(t for t in tasks if t.qtype == "nearest")
    assert classify_error(nearest, "Exit Z") == "named an exit that does not exist"
    assert classify_error(nearest, None) == "unparseable answer"


def test_wilson_interval_behaves():
    lo, hi = wilson(50, 100)
    assert lo < 0.5 < hi and 0.39 < lo and hi < 0.61
    assert wilson(0, 0) == (0.0, 0.0)


def sample_request(tasks, image=b"\x89PNGfake"):
    return Request(tasks[0], "image", "Q? Answer: x", image)


def echo_transport(seen, reply, statuses=()):
    queue = list(statuses)

    def handler(request):
        seen.append(json.loads(request.content))
        if queue:
            return httpx.Response(queue.pop(0), headers={"retry-after": "0"}, text="slow down")
        return httpx.Response(200, json=reply)

    return httpx.MockTransport(handler)


def test_anthropic_request_shape_and_parsing(tasks):
    seen = []
    reply = {"content": [{"type": "text", "text": "Answer: yes"}]}
    client = AnthropicClient("model-x", transport=echo_transport(seen, reply))
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: yes"
    parts = seen[0]["messages"][0]["content"]
    assert parts[0]["type"] == "image" and parts[0]["source"]["media_type"] == "image/png"
    assert parts[1] == {"type": "text", "text": "Q? Answer: x"}


def test_openai_request_shape_and_parsing(tasks):
    seen = []
    reply = {"choices": [{"message": {"content": "Answer: no"}}]}
    client = OpenAIClient("model-y", transport=echo_transport(seen, reply))
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: no"
    assert seen[0]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_google_request_shape_and_parsing(tasks):
    seen = []
    reply = {"candidates": [{"content": {"parts": [{"text": "Answer: Exit B"}]}}]}
    client = GoogleClient("model-z", transport=echo_transport(seen, reply))
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: Exit B"
    assert seen[0]["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"


def test_blind_requests_carry_no_image(tasks):
    seen = []
    reply = {"content": [{"type": "text", "text": "Answer: unknown"}]}
    client = AnthropicClient("m", transport=echo_transport(seen, reply))
    asyncio.run(client.ask(sample_request(tasks, image=None)))
    assert [p["type"] for p in seen[0]["messages"][0]["content"]] == ["text"]


def test_rate_limits_are_retried_then_succeed(tasks):
    seen = []
    reply = {"content": [{"type": "text", "text": "Answer: yes"}]}
    client = AnthropicClient("m", transport=echo_transport(seen, reply, statuses=[429, 503]))
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: yes"
    assert len(seen) == 3


def test_bad_requests_fail_fast_and_missing_keys_are_explained(tasks, monkeypatch):
    seen = []
    client = AnthropicClient("m", transport=echo_transport(seen, {}, statuses=[400]))
    with pytest.raises(ModelError):
        asyncio.run(client.ask(sample_request(tasks)))
    assert len(seen) == 1
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ModelError, match="OPENAI_API_KEY"):
        make_client("openai:whatever")


def test_openrouter_request_shape_and_parsing(tasks):
    seen = []
    reply = {"choices": [{"message": {"content": "Answer: Exit C"}}]}
    client = OpenRouterClient("vendor/some-model", transport=echo_transport(seen, reply))
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: Exit C"
    body = seen[0]
    assert body["model"] == "vendor/some-model" and body["max_tokens"] == 2048
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_openrouter_error_inside_a_200_reply_is_an_api_error(tasks):
    seen = []
    client = OpenRouterClient("m", transport=echo_transport(seen, {"error": {"message": "provider overloaded"}}))
    with pytest.raises(ModelError, match="provider overloaded"):
        asyncio.run(client.ask(sample_request(tasks)))


def test_openrouter_missing_content_becomes_empty_text(tasks):
    seen = []
    reply = {"choices": [{"message": {"content": None}, "finish_reason": "length"}]}
    client = OpenRouterClient("m", transport=echo_transport(seen, reply))
    assert asyncio.run(client.ask(sample_request(tasks))) == ""


def test_model_ids_with_slashes_and_colons_survive(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    client = make_client("openrouter:nvidia/some-model:free")
    assert client.model == "nvidia/some-model:free"
    assert client.name == "openrouter:nvidia/some-model:free"


def test_local_provider_needs_no_key_and_points_at_localhost(tasks):
    seen = []
    reply = {"choices": [{"message": {"content": "Answer: no"}}]}
    client = make_client("local:llama3.2-vision")
    assert client.name == "local:llama3.2-vision" and client.url == "http://localhost:11434/v1/chat/completions"
    client = __import__("vtf.models", fromlist=["LocalClient"]).LocalClient(
        "m", transport=echo_transport(seen, reply), base_url="http://127.0.0.1:1234/v1/")
    assert client.url == "http://127.0.0.1:1234/v1/chat/completions"
    assert asyncio.run(client.ask(sample_request(tasks))) == "Answer: no"


def test_brief_prompts_ask_for_the_answer_only(tasks):
    assert "Do not explain" in prompt_for(tasks[0], brief=True)
    assert "Do not explain" not in prompt_for(tasks[0])


def test_brief_runs_are_labelled_and_complete(tasks, tmp_path):
    edits = {pid: edit_door_ids(p) for pid, p in group_by_pair(tasks).items()}
    jobs = plan_jobs(tasks[:4], ("image",), ["cad"], 0.0, 0.0)
    path = tmp_path / "brief.jsonl"
    asyncio.run(run(MockClient("ideal"), jobs, path, edits, concurrency=2, px=16, brief=True))
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 4 and all(r["model"] == "mock:ideal (brief)" for r in rows)
