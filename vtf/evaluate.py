import argparse
import asyncio
import io
import json
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .grade import blind_prompt, grade, parse, prompt_for
from .models import ModelError, Request, make_client
from .necessity import edit_door_ids, group_by_pair
from .render import STYLES, RenderConfig, pair_seed, render_task
from .tasks import Task
from .taxonomy import classify_error

CONDITIONS = ("image", "blind", "occluded")
MAX_EDGE = 1568


@dataclass
class Job:
    task: Task
    condition: str
    style: str
    severity: float
    clutter: float

    @property
    def key(self):
        return f"{self.task.id}|{self.condition}|{self.style}|{self.severity}|{self.clutter}"


def plan_jobs(tasks, conditions, styles, severity, clutter):
    jobs = []
    for task in tasks:
        for condition in conditions:
            if condition == "image":
                jobs += [Job(task, "image", s, severity, clutter) for s in styles]
            elif condition == "occluded":
                jobs.append(Job(task, "occluded", "cad", 0.0, clutter))
            else:
                jobs.append(Job(task, "blind", "none", 0.0, 0.0))
    return jobs


def render_png(job, edits, px):
    cfg = RenderConfig(style=job.style, severity=job.severity, clutter=job.clutter, px_per_m=px,
                       seed=pair_seed(job.task.pair_id),
                       occlude=tuple(edits[job.task.pair_id]) if job.condition == "occluded" else ())
    img = render_task(job.task, cfg)
    if max(img.size) > MAX_EDGE:
        scale = MAX_EDGE / max(img.size)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def load_done(path):
    done = set()
    if Path(path).exists():
        with open(path) as f:
            for line in f:
                row = json.loads(line)
                if not row.get("api_error"):
                    done.add(row["key"])
    return done


def make_row(job, model, text, error, seconds):
    task = job.task
    parsed = None if error else parse(text, task.answer_type)
    correct = bool(not error and grade(task, text))
    return {
        "key": job.key, "model": model, "task_id": task.id, "pair_id": task.pair_id, "role": task.role,
        "qtype": task.qtype, "condition": job.condition, "style": job.style, "severity": job.severity,
        "clutter": job.clutter, "answer": task.answer, "parsed": parsed, "correct": correct,
        "abstained": parsed == "unknown", "api_error": bool(error), "error_text": error,
        "mistake": None if (correct or error) else classify_error(task, parsed),
        "difficulty": task.meta.get("difficulty"), "rooms": task.meta.get("rooms"),
        "hazards": task.meta.get("hazards"), "response": text, "seconds": round(seconds, 2),
    }


async def run(client, jobs, out_path, edits, concurrency=6, px=36, progress_every=25, brief=False):
    done = load_done(out_path)
    todo = [j for j in jobs if j.key not in done]
    gate, lock = asyncio.Semaphore(concurrency), asyncio.Lock()
    counter = {"n": 0, "errors": 0}

    async def work(job, sink):
        async with gate:
            image = None
            if job.condition != "blind":
                image = await asyncio.to_thread(render_png, job, edits, px)
            prompt = blind_prompt(job.task, brief) if job.condition == "blind" else prompt_for(job.task, brief)
            started, error, text = time.time(), None, ""
            try:
                text = await client.ask(Request(job.task, job.condition, prompt, image))
            except ModelError as err:
                error = str(err)
            row = make_row(job, client.name + (" (brief)" if brief else ""), text, error, time.time() - started)
        async with lock:
            sink.write(json.dumps(row) + "\n")
            sink.flush()
            counter["n"] += 1
            counter["errors"] += bool(error)
            if counter["n"] % progress_every == 0:
                print(f"  {counter['n']}/{len(todo)} done, {counter['errors']} api errors")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "a") as sink:
        await asyncio.gather(*(work(j, sink) for j in todo))
    return len(todo), counter["errors"]


def estimate_tokens(jobs, px):
    total = 0
    for j in jobs:
        if j.condition == "blind":
            continue
        w, h = (j.task.spec.width + 7) * px, (j.task.spec.height + 7) * px
        scale = min(1.0, MAX_EDGE / max(w, h))
        total += (w * scale) * (h * scale) / 750
    return int(total)


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="data/tasks.jsonl")
    ap.add_argument("--model", required=True, help="anthropic:<id>, openai:<id>, google:<id> or mock:<policy>")
    ap.add_argument("--conditions", nargs="+", default=list(CONDITIONS), choices=CONDITIONS)
    ap.add_argument("--styles", nargs="+", default=["cad"], choices=STYLES)
    ap.add_argument("--severity", type=float, default=0.4)
    ap.add_argument("--clutter", type=float, default=0.3)
    ap.add_argument("--px", type=int, default=36)
    ap.add_argument("--limit", type=int, help="random sample of N pairs, spread across difficulty levels")
    ap.add_argument("--sample-seed", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--temperature", type=float)
    ap.add_argument("--out", default="results")
    ap.add_argument("--brief", action="store_true", help="ask for the final answer only: far cheaper and faster")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with open(args.tasks) as f:
        tasks = [Task.model_validate_json(line) for line in f if line.strip()]
    pairs = group_by_pair(tasks)
    if args.limit:
        keep = set(random.Random(args.sample_seed).sample(sorted(pairs), min(args.limit, len(pairs))))
        tasks = [t for t in tasks if t.pair_id in keep]
        pairs = {k: v for k, v in pairs.items() if k in keep}
    edits = {pid: edit_door_ids(p) for pid, p in pairs.items()}
    jobs = plan_jobs(tasks, args.conditions, args.styles, args.severity, args.clutter)

    if args.dry_run:
        print(f"{len(jobs)} requests across {len(tasks)} tasks")
        print(f"about {estimate_tokens(jobs, args.px):,} image tokens in total")
        return

    kw = {} if args.model.startswith("mock") else {"max_tokens": args.max_tokens, "temperature": args.temperature}
    client = make_client(args.model, **kw)
    label = client.name + (" (brief)" if args.brief else "")
    out_path = Path(args.out) / f"{safe_name(label)}.jsonl"

    async def go():
        try:
            return await run(client, jobs, out_path, edits, args.concurrency, args.px, brief=args.brief)
        finally:
            await client.close()

    ran, errors = asyncio.run(go())
    print(f"{label}: ran {ran} new requests ({errors} api errors) -> {out_path}")


if __name__ == "__main__":
    main()
