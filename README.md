# Visual Task Factory: floor-plan evacuation

Can a frontier model escape the building? Synthetic floor plans, questions with
provable answers, counterfactual twins, and an independent pixel-level validator.

## Run it in Docker (what judges will do)

    docker build -t vtf .
    docker run --rm -v "$PWD:/app" vtf                      # tests, dataset, validation, audits, samples
    docker run --rm -p 8501:8501 vtf streamlit run app.py --server.address 0.0.0.0
    docker run --rm -e GOOGLE_API_KEY -v "$PWD:/app" vtf python -m vtf.evaluate --model google:<id> --limit 30 --brief

The first command writes logs to evidence/ (one per step plus summary.md), plus data/ and sample_tasks/.
Use --fast for a quicker run (python -m vtf.run_all --fast) or --full for the large audit in the write-up.
On Windows PowerShell replace $PWD with ${PWD}.

## Run it without Docker

    pip install -r requirements.txt
    python -m vtf.make_dataset --per-cell 8 --out data/tasks.jsonl
    python -m vtf.validate                      # image-only answers vs oracle
    python -m vtf.validate --clutter 0.6        # same, with furniture distractors
    python -m vtf.render --limit 8 --out data/images
    python -m vtf.necessity --tasks data/tasks_audit.jsonl
    python -m pytest -q

## Evaluate a model

    export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY / GOOGLE_API_KEY
    python -m vtf.evaluate --model anthropic:<model-id> --limit 40 --dry-run
    python -m vtf.evaluate --model anthropic:<model-id> --limit 40 --styles cad photo
    python -m vtf.evaluate --model openai:<model-id> --limit 40 --styles cad photo
    python -m vtf.evaluate --model google:<model-id> --limit 40 --styles cad photo
    python -m vtf.evaluate --model openrouter:<vendor/model-id> --limit 40 --styles cad photo   # OPENROUTER_API_KEY
    python -m vtf.analyze --results results --out report

Three conditions per task: image, blind (no image), occluded (edit doors hidden).
Runs are resumable (finished requests are skipped; API errors are retried next run).
Offline smoke test: --model mock:ideal | mock:prior | mock:guesser | mock:noisy:0.8

## Dashboard

    streamlit run app.py

Tabs: Overview (key findings, image vs hidden vs blind), Degradation (curves by difficulty,
question type, style), Necessity (abstention plus the dataset design audits), Failures
(taxonomy and a plan-by-plan inspector showing the model's mistake next to the twin plan),
Dataset & validation (balance, pixel-reader agreement, pair explorer).
It reads results/ (falls back to results_demo/, which holds simulated mock models),
data/tasks.jsonl, data/necessity.json and data/pixel_check*.json. Paths are editable in the sidebar.

## Pipeline

1. generate.py   seeded plan generator -> FloorPlanSpec (rooms, doors, exits)
2. questions.py  four question types, each built as a base + twin pair
3. oracle.py     answers computed from the spec (graph search on door-to-door distance)
4. render.py     SVG -> PNG in four styles (cad, sketch, scan, photo) plus dials
5. pixels.py     reads ONLY the image: scale bar, walls, door gaps, symbols, letters
6. validate.py   pixel answers must equal oracle answers
7. grade.py      prompt suffix, blind (no-image) prompt, answer parsing
8. models.py / evaluate.py / analyze.py / taxonomy.py   evaluator, report, failure taxonomy
9. dashboard.py  Streamlit app (run via app.py)
10. necessity.py  prior baseline, shallow-pixel baseline, evidence occlusion, pair localization

## Question types

reach, nearest exit, door count, wheelchair-accessible route (doors >= 0.9 m).
Every pair flips its answer with one minimal edit (blocked door, opened shortcut,
narrowed door). Pair-level scoring needs both members right.

## Submission checklist (Track 2)

| Deliverable | Where it lives |
|---|---|
| Runnable source code | this folder; Dockerfile; python -m vtf.run_all |
| Sample outputs | sample_tasks/ (plans, twins, answers); results/ and report/ after real model runs |
| Validation evidence | evidence/*.log, data/pixel_check*.json, data/necessity.json |
| Technical explanation | the project document |
| Walkthrough video | record the steps in the run guide |
