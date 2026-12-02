import argparse
import json
from collections import defaultdict

from .pixels import read_plan
from .render import RenderConfig, pair_seed, render_task
from .tasks import Task


def check_task(task: Task, px_per_m=48, clutter=0.0):
    cfg = RenderConfig(style="cad", severity=0.0, clutter=clutter, px_per_m=px_per_m, seed=pair_seed(task.pair_id))
    try:
        reading = read_plan(render_task(task, cfg))
        got = reading.answer(task.qtype)
        doors_seen = len(reading.doors)
    except Exception as err:
        return {"id": task.id, "qtype": task.qtype, "expected": task.answer, "got": None, "ok": False,
                "error": f"{type(err).__name__}: {err}", "doors_seen": 0, "doors_true": len(task.spec.doors)}
    return {"id": task.id, "qtype": task.qtype, "expected": task.answer, "got": got, "ok": got == task.answer,
            "doors_seen": doors_seen, "doors_true": len(task.spec.doors)}


def check_dataset(tasks, **kw):
    return [check_task(t, **kw) for t in tasks]


def summarize(results):
    table = defaultdict(lambda: [0, 0])
    for r in results:
        table[r["qtype"]][0] += r["ok"]
        table[r["qtype"]][1] += 1
    lines = [f"  {q:<11}{ok}/{n}" for q, (ok, n) in sorted(table.items())]
    total_ok = sum(r["ok"] for r in results)
    return "\n".join(lines + [f"  {'all':<11}{total_ok}/{len(results)}"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="data/tasks.jsonl")
    ap.add_argument("--clutter", type=float, default=0.0)
    ap.add_argument("--px", type=int, default=48)
    ap.add_argument("--report", default="data/pixel_check.json")
    args = ap.parse_args()
    with open(args.tasks) as f:
        tasks = [Task.model_validate_json(line) for line in f if line.strip()]
    results = check_dataset(tasks, px_per_m=args.px, clutter=args.clutter)
    print("pixel-level answers vs oracle answers")
    print(summarize(results))
    bad = [r for r in results if not r["ok"]]
    for r in bad[:10]:
        print("  mismatch:", r)
    with open(args.report, "w") as f:
        json.dump(results, f, indent=1)


if __name__ == "__main__":
    main()
