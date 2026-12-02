import argparse
import json
from collections import defaultdict
from pathlib import Path

from .necessity import group_by_pair
from .questions import QTYPES
from .render import RenderConfig, pair_seed, render_task
from .tasks import Task
from .validate import check_task


def spread(items, count):
    if len(items) <= count:
        return items
    step = (len(items) - 1) / (count - 1) if count > 1 else 0
    return [items[round(i * step)] for i in range(count)]


def export_pairs(tasks_path, out_dir, per_type=2, px=30):
    with open(tasks_path) as f:
        tasks = [Task.model_validate_json(line) for line in f if line.strip()]
    pairs = group_by_pair(tasks)
    chosen = defaultdict(list)
    for pair_id, pair in sorted(pairs.items(), key=lambda kv: kv[1]["base"].meta.get("difficulty", 0)):
        chosen[pair["base"].qtype].append(pair_id)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    index = ["# Sample task packages", "", "Each folder holds a base plan, its twin, and the facts about both.", ""]
    for qtype in QTYPES:
        for pair_id in spread(chosen[qtype], per_type):
            pair = pairs[pair_id]
            folder = out / pair_id
            folder.mkdir(exist_ok=True)
            record = {"pair_id": pair_id, "question_type": qtype, "question": pair["base"].question,
                      "difficulty": pair["base"].meta.get("difficulty"), "twin_edit": pair["twin"].edit}
            for role in ("base", "twin"):
                task = pair[role]
                cfg = RenderConfig(style="cad", clutter=0.2, px_per_m=px, seed=pair_seed(pair_id))
                render_task(task, cfg).save(folder / f"{role}.png")
                checked = check_task(task)
                record[role] = {"correct_answer": task.answer, "pixel_reader_answer": checked["got"],
                                "pixel_reader_agrees": checked["ok"]}
            (folder / "pair.json").write_text(json.dumps(record, indent=2))
            index.append(f"- `{pair_id}`: {qtype}, base answer {pair['base'].answer!r}, twin answer {pair['twin'].answer!r}")
    (out / "README.md").write_text("\n".join(index) + "\n")
    return len([p for p in out.iterdir() if p.is_dir()])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="data/tasks.jsonl")
    ap.add_argument("--out", default="sample_tasks")
    ap.add_argument("--per-type", type=int, default=2)
    args = ap.parse_args()
    print(f"exported {export_pairs(args.tasks, args.out, args.per_type)} sample pairs to {args.out}/")


if __name__ == "__main__":
    main()
