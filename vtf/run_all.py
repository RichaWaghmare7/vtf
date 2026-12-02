import argparse
import subprocess
import sys
import time
from pathlib import Path

PY = sys.executable


def run_step(name, args, evidence):
    log = evidence / f"{name}.log"
    started = time.time()
    done = subprocess.run([PY, "-m", *args], capture_output=True, text=True)
    log.write_text(f"$ python -m {' '.join(args)}\n\n{done.stdout}\n{done.stderr}")
    return {"name": name, "ok": done.returncode == 0, "seconds": time.time() - started, "log": log.name}


def plan(args):
    audit_cells = 12 if args.full else 4 if args.fast else 6
    steps = []
    if not args.skip_tests:
        steps.append(("tests", ["pytest", "-q"]))
    steps += [
        ("dataset", ["vtf.make_dataset", "--per-cell", "8", "--out", "data/tasks.jsonl"]),
        ("pixel_check", ["vtf.validate"]),
        ("pixel_check_clutter", ["vtf.validate", "--clutter", "0.6", "--report", "data/pixel_check_clutter.json"]),
        ("audit_dataset", ["vtf.make_dataset", "--levels", "0.1", "0.35", "0.6", "0.85", "1.0", "--per-cell",
                           str(audit_cells), "--seed", "31", "--out", "data/tasks_audit.jsonl"]),
        ("necessity", ["vtf.necessity", "--tasks", "data/tasks_audit.jsonl"]),
        ("sample_tasks", ["vtf.export", "--tasks", "data/tasks.jsonl", "--out", "sample_tasks"]),
    ]
    if list(Path("results").glob("*.jsonl")):
        steps.append(("report", ["vtf.analyze", "--results", "results", "--out", "report"]))
    return steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="smaller audit set")
    ap.add_argument("--full", action="store_true", help="the larger audit set used in the write-up")
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()

    evidence = Path("evidence")
    evidence.mkdir(exist_ok=True)
    results = []
    for name, cmd in plan(args):
        print(f"running {name} ...", flush=True)
        result = run_step(name, cmd, evidence)
        results.append(result)
        print(f"  {'ok' if result['ok'] else 'FAILED'} in {result['seconds']:.0f}s (log: evidence/{result['log']})", flush=True)

    lines = ["# Run summary", "", "| step | result | seconds | log |", "|---|---|---|---|"]
    lines += [f"| {r['name']} | {'ok' if r['ok'] else 'FAILED'} | {r['seconds']:.0f} | {r['log']} |" for r in results]
    (evidence / "summary.md").write_text("\n".join(lines) + "\n")
    failed = [r["name"] for r in results if not r["ok"]]
    print("all steps passed" if not failed else f"failed steps: {', '.join(failed)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
