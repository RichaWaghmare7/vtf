import argparse
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product

import numpy as np
from PIL import Image

from .pixels import read_plan
from .questions import QTYPES
from .render import MARGIN, STYLES, RenderConfig, pair_seed, render_task
from .tasks import Task

PALETTE = {
    "red": (209, 44, 44),
    "orange": (232, 130, 12),
    "green": (27, 143, 77),
    "yellow": (255, 213, 74),
    "blue": (26, 79, 214),
}


def group_by_pair(tasks):
    pairs = defaultdict(dict)
    for t in tasks:
        pairs[t.pair_id][t.role] = t
    return pairs


def edit_door_ids(pair):
    edit = pair["twin"].edit
    return sorted(set(edit["state_changes"]) | set(edit["width_changes"]))


def prior_baseline(tasks):
    report = {}
    for qtype in QTYPES:
        subset = [t for t in tasks if t.qtype == qtype]
        counts = Counter(t.answer for t in subset)
        guess, hits = counts.most_common(1)[0]
        pairs = group_by_pair(subset)
        both = sum(all(t.answer == guess for t in p.values()) for p in pairs.values())
        report[qtype] = {
            "best_constant_guess": guess,
            "task_accuracy": hits / len(subset),
            "pair_accuracy": both / len(pairs),
            "uniform_chance": 1 / len(counts),
        }
    return report


def color_features(img):
    arr = np.asarray(img.convert("RGB")).astype(np.int16)
    shares = [(np.abs(arr - np.array(c)).sum(axis=2) < 90).mean() for c in PALETTE.values()]
    dark = (arr.sum(axis=2) < 150).mean()
    return shares + [dark, arr.shape[1] / arr.shape[0]]


def shallow_baseline(tasks, px=24, folds=5):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    feats = {}
    for t in tasks:
        cfg = RenderConfig(style="cad", clutter=0.3, px_per_m=px, seed=pair_seed(t.pair_id))
        feats[t.id] = color_features(render_task(t, cfg))
    report = {}
    for qtype in QTYPES:
        subset = [t for t in tasks if t.qtype == qtype]
        X = np.array([feats[t.id] for t in subset])
        y = np.array([t.answer for t in subset])
        groups = np.array([t.pair_id for t in subset])
        guesses = np.empty(len(subset), dtype=object)
        for train, test in GroupKFold(n_splits=folds).split(X, y, groups):
            if len(set(y[train])) < 2:
                guesses[test] = y[train][0]
                continue
            model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
            model.fit(X[train], y[train])
            guesses[test] = model.predict(X[test])
        hit = guesses == y
        pairs = defaultdict(list)
        for t, ok in zip(subset, hit):
            pairs[t.pair_id].append(ok)
        majority = Counter(y).most_common(1)[0][1] / len(y)
        report[qtype] = {
            "task_accuracy": float(hit.mean()),
            "majority_accuracy": majority,
            "pair_accuracy": float(np.mean([all(v) for v in pairs.values()])),
        }
    return report


def nearest_seen(reading, spec, door_id):
    d = spec.door(door_id)
    x, y = d.x + MARGIN, d.y + MARGIN
    return min(range(len(reading.doors)), key=lambda i: math.hypot(reading.doors[i].x - x, reading.doors[i].y - y))


def possible_answers(reading, qtype, unknown):
    answers = set()
    for combo in product(("closed", "narrow", "wide"), repeat=len(unknown)):
        doors = [replace(d) for d in reading.doors]
        for i, state in zip(unknown, combo):
            d = doors[i]
            opened = "exit" if reading.outside in d.sides else "open"
            if state == "closed":
                d.kind = "blocked"
            else:
                d.kind = opened
                d.width = 0.8 if state == "narrow" else 1.2
        answers.add(replace(reading, doors=doors).answer(qtype))
    return answers


def occlusion_report(tasks):
    pairs = group_by_pair(tasks)
    tally = defaultdict(lambda: Counter())
    for pair_id, pair in pairs.items():
        ids = edit_door_ids(pair)
        for task in pair.values():
            cfg = RenderConfig(style="cad", px_per_m=48, seed=pair_seed(pair_id))
            reading = read_plan(render_task(task, cfg))
            hidden = sorted({nearest_seen(reading, task.spec, d) for d in ids})
            rng = random.Random(pair_id + task.role)
            others = [i for i in range(len(reading.doors)) if i not in hidden]
            decoys = sorted(rng.sample(others, min(len(hidden), len(others))))

            hidden_set = possible_answers(reading, task.qtype, hidden)
            decoy_set = possible_answers(reading, task.qtype, decoys)
            t = tally[task.qtype]
            t["n"] += 1
            t["hidden_undetermined"] += len(hidden_set) > 1 and task.answer in hidden_set
            t["decoy_still_determined"] += decoy_set == {task.answer}
    return {
        q: {
            "tasks": c["n"],
            "undetermined_when_evidence_hidden": c["hidden_undetermined"] / c["n"],
            "still_determined_when_decoys_hidden": c["decoy_still_determined"] / c["n"],
        }
        for q, c in tally.items()
    }


def localization_report(tasks, styles=STYLES, limit=40, px=20):
    pairs = list(group_by_pair(tasks).items())[:limit]
    out = {}
    for style in styles:
        identical = differ = 0
        for pair_id, pair in pairs:
            ids = tuple(edit_door_ids(pair))
            seed = pair_seed(pair_id)
            plain = [np.asarray(render_task(pair[r], RenderConfig(style=style, severity=0.5, clutter=0.3, px_per_m=px, seed=seed)))
                     for r in ("base", "twin")]
            masked = [np.asarray(render_task(pair[r], RenderConfig(style=style, severity=0.5, clutter=0.3, px_per_m=px, seed=seed, occlude=ids)))
                      for r in ("base", "twin")]
            differ += not np.array_equal(plain[0], plain[1])
            identical += np.array_equal(masked[0], masked[1])
        out[style] = {"pairs": len(pairs), "images_differ_before": differ, "pixel_identical_after_occlusion": identical}
    return out


def example_figure(pair, path, px=22):
    ids = tuple(edit_door_ids(pair))
    seed = pair_seed(pair["base"].pair_id)
    tiles = []
    for ids_used in ((), ids):
        for role in ("base", "twin"):
            cfg = RenderConfig(style="cad", clutter=0.3, px_per_m=px, seed=seed, occlude=ids_used)
            tiles.append(render_task(pair[role], cfg))
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 2, h * 2), "white")
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % 2) * w, (i // 2) * h))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="data/tasks.jsonl")
    ap.add_argument("--out", default="data/necessity.json")
    ap.add_argument("--figure", default="data/necessity_example.png")
    ap.add_argument("--loc-pairs", type=int, default=40)
    args = ap.parse_args()
    with open(args.tasks) as f:
        tasks = [Task.model_validate_json(line) for line in f if line.strip()]

    report = {"tasks": len(tasks)}
    report["prior_only"] = prior_baseline(tasks)
    report["shallow_pixels"] = shallow_baseline(tasks)
    report["occlusion"] = occlusion_report(tasks)
    report["pair_localization"] = localization_report(tasks, limit=args.loc_pairs)

    print("1) no-image prior baseline (best constant answer)")
    for q, r in report["prior_only"].items():
        print(f"   {q:<11} task {r['task_accuracy']:.0%}  pair {r['pair_accuracy']:.0%}  (guess {r['best_constant_guess']!r})")
    print("2) shallow colour-count classifier, pair-grouped CV")
    for q, r in report["shallow_pixels"].items():
        print(f"   {q:<11} task {r['task_accuracy']:.0%} vs majority {r['majority_accuracy']:.0%}  pair {r['pair_accuracy']:.0%}")
    print("3) hide the evidence: answer undetermined / decoys: still determined")
    for q, r in report["occlusion"].items():
        print(f"   {q:<11} {r['undetermined_when_evidence_hidden']:.0%} / {r['still_determined_when_decoys_hidden']:.0%}")
    print("4) base vs twin pixel-identical once edit doors are occluded")
    for s, r in report["pair_localization"].items():
        print(f"   {s:<7} {r['pixel_identical_after_occlusion']}/{r['pairs']}  (differed before: {r['images_differ_before']}/{r['pairs']})")

    with open(args.out, "w") as f:
        json.dump(report, f, indent=1)
    first = next(iter(group_by_pair(tasks).values()))
    example_figure(first, args.figure)


if __name__ == "__main__":
    main()
