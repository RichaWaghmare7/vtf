import argparse
import json
from collections import Counter
from pathlib import Path

from .questions import QTYPES, make_pair


def build(levels, per_cell, seed, max_tries=800):
    tasks, skipped = [], 0
    counter = seed * 100_000
    for level in levels:
        for qtype in QTYPES:
            made = 0
            for _ in range(max_tries):
                counter += 1
                pair = make_pair(qtype, counter, level)
                if pair is None:
                    skipped += 1
                    continue
                tasks.extend(pair)
                made += 1
                if made == per_cell:
                    break
            else:
                print(f"gave up on {qtype} at level {level} after {max_tries} tries")
    return tasks, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", type=float, nargs="+", default=[0.2, 0.5, 0.8])
    ap.add_argument("--per-cell", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="data/tasks.jsonl")
    args = ap.parse_args()

    tasks, skipped = build(args.levels, args.per_cell, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for t in tasks:
            f.write(t.model_dump_json() + "\n")

    print(f"{len(tasks)} tasks ({len(tasks) // 2} pairs), {skipped} candidates rejected")
    for qtype in QTYPES:
        answers = Counter(t.answer for t in tasks if t.qtype == qtype)
        print(f"  {qtype:<11}{dict(sorted(answers.items()))}")


if __name__ == "__main__":
    main()
