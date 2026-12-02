import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from .analyze import QTYPES, breakdown, headline, load_results, pair_frame, prior_reference, taxonomy
from .necessity import edit_door_ids, group_by_pair
from .render import RenderConfig, pair_seed, render_task
from .tasks import Task

CONDITION_LABEL = {"image": "image", "occluded": "evidence hidden", "blind": "no image"}


def default_results():
    for folder in ("results", "results_demo"):
        if list(Path(folder).glob("*.jsonl")):
            return folder
    return "results"


@st.cache_data(show_spinner=False)
def read_results(folder, stamp):
    return load_results(folder)


@st.cache_data(show_spinner=False)
def read_tasks(path, stamp):
    with open(path) as f:
        return {t.id: t for t in (Task.model_validate_json(l) for l in f if l.strip())}


@st.cache_data(show_spinner=False)
def read_json(path, stamp):
    with open(path) as f:
        return json.load(f)


def stamp(path):
    p = Path(path)
    return p.stat().st_mtime if p.exists() else 0


def apply_filters(df, models, styles, qtypes, levels):
    keep = df["model"].isin(models) & df["qtype"].isin(qtypes)
    keep &= (df["condition"] != "image") | df["style"].isin(styles)
    keep &= df["difficulty"].between(levels[0], levels[1])
    return df[keep & ~df["api_error"]]


def figure_headline(head, reference):
    fig = go.Figure()
    for model, part in head.groupby("model"):
        part = part.set_index("condition").reindex(list(CONDITION_LABEL)).dropna(subset=["task_acc"])
        fig.add_bar(name=model, x=[CONDITION_LABEL[c] for c in part.index], y=part["task_acc"],
                    error_y=dict(type="data", symmetric=False, array=part["task_hi"] - part["task_acc"],
                                 arrayminus=part["task_acc"] - part["task_lo"]))
    fig.add_hline(y=reference, line_dash="dot", annotation_text="best constant guess")
    fig.update_layout(barmode="group", yaxis=dict(range=[0, 1.05], title="task accuracy"), height=380,
                      margin=dict(t=30, b=20))
    return fig


def figure_degradation(df, metric, qtypes):
    data = breakdown(df, ["qtype", "difficulty"])
    data = data[data["qtype"].isin(qtypes)]
    column = "task_acc" if metric == "task" else "pair_acc"
    fig = px.line(data.sort_values("difficulty"), x="difficulty", y=column, color="model", facet_col="qtype",
                  facet_col_wrap=2, markers=True, range_y=[0, 1.05], height=520,
                  labels={column: f"{metric} accuracy", "difficulty": "difficulty dial"})
    fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    return fig


def figure_grouped(data, x, column, label):
    fig = px.bar(data, x=x, y=column, color="model", barmode="group", range_y=[0, 1.05], height=360,
                 labels={column: label}, hover_data={"n": True} if "n" in data else None)
    fig.update_layout(margin=dict(t=20, b=20))
    return fig


def figure_taxonomy(tax):
    fig = px.bar(tax, y="model", x="count", color="mistake", orientation="h", height=320 + 40 * tax["model"].nunique())
    fig.update_layout(legend=dict(font=dict(size=10)), margin=dict(t=20, b=20))
    return fig


def figure_dataset(tasks):
    rows = [{"question": t.qtype, "difficulty": t.meta.get("difficulty"), "answer": t.answer} for t in tasks.values()]
    frame = pd.DataFrame(rows)
    levels = px.histogram(frame, x="difficulty", color="question", barmode="group", height=320)
    answers = px.histogram(frame, x="answer", facet_col="question", facet_col_wrap=2, height=480)
    answers.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
    answers.update_xaxes(matches=None, showticklabels=True)
    return levels, answers


@st.cache_data(show_spinner=False, max_entries=64)
def picture(tasks_path, stamp_, task_id, style, severity, clutter, hide, px_per_m=24):
    tasks = read_tasks(tasks_path, stamp_)
    task = tasks[task_id]
    edits = tuple(edit_door_ids(group_by_pair(
        [t for t in tasks.values() if t.pair_id == task.pair_id])[task.pair_id])) if hide else ()
    cfg = RenderConfig(style=style if style != "none" else "cad", severity=severity, clutter=clutter,
                       px_per_m=px_per_m, seed=pair_seed(task.pair_id), occlude=edits)
    return render_task(task, cfg)


def findings(df, head):
    notes = []
    image = head[head["condition"] == "image"]
    if len(image):
        best = image.sort_values("task_acc").iloc[-1]
        notes.append(f"**Best on the real task:** {best['model']} at {best['task_acc']:.0%} task accuracy "
                     f"and {best['pair_acc']:.0%} pair accuracy.")
        gaps = (image["task_acc"] - image["pair_acc"]) * 100
        notes.append(f"**Pair accuracy is the harder test:** it sits {gaps.min():.0f} to {gaps.max():.0f} points below "
                     "task accuracy, meaning models often answer one plan right without noticing the edit that flips it.")
    for cond, text in (("occluded", "evidence hidden"), ("blind", "no image")):
        part = head[head["condition"] == cond]
        if len(part):
            notes.append(f"**{text.capitalize()}:** abstention ranges {part['abstain'].min():.0%} to "
                         f"{part['abstain'].max():.0%}; best-model accuracy is {part['task_acc'].max():.0%}.")
    by_q = breakdown(df, ["qtype"])
    if len(by_q):
        worst = by_q.groupby("qtype")["task_acc"].mean().sort_values()
        notes.append(f"**Hardest question type:** {worst.index[0]} ({worst.iloc[0]:.0%} average task accuracy); "
                     f"easiest is {worst.index[-1]} ({worst.iloc[-1]:.0%}).")
    by_d = breakdown(df, ["difficulty"])
    if by_d["difficulty"].nunique() > 1:
        curve = by_d.groupby("difficulty")["task_acc"].mean()
        notes.append(f"**Difficulty effect:** average accuracy moves from {curve.iloc[0]:.0%} at the easiest level "
                     f"to {curve.iloc[-1]:.0%} at the hardest.")
    return notes


def show_overview(df, head):
    if any(m.startswith("mock:") for m in df["model"].unique()):
        st.warning("These results include simulated mock models used for testing the pipeline, not real AI systems.")
    cols = st.columns(3)
    image = head[head["condition"] == "image"]
    cols[0].metric("Responses scored", f"{len(df):,}")
    cols[1].metric("Models", df["model"].nunique())
    cols[2].metric("Best image task accuracy", f"{image['task_acc'].max():.0%}" if len(image) else "n/a")
    st.subheader("Key findings")
    for note in findings(df, head):
        st.markdown(f"- {note}")
    st.subheader("Does the model need the image, and does it use it?")
    st.plotly_chart(figure_headline(head, prior_reference(df)), width="stretch")
    table = head.assign(condition=head["condition"].map(CONDITION_LABEL))[
        ["model", "condition", "tasks", "task_acc", "pairs", "pair_acc", "abstain"]]
    st.dataframe(table.style.format({"task_acc": "{:.0%}", "pair_acc": "{:.0%}", "abstain": "{:.0%}"}),
                 width="stretch", hide_index=True)
    with st.expander("How to read these numbers"):
        st.markdown(
            "- **Task accuracy**: share of individual questions answered correctly (bars show 95% Wilson intervals).\n"
            "- **Pair accuracy**: both plans in a counterfactual pair answered correctly. The twin differs by one door, "
            "so a model that ignores the picture and guesses a constant scores 0%.\n"
            "- **Evidence hidden / no image**: the answer is not determinable, so the right behavior is to abstain.")


def show_degradation(df):
    left, right = st.columns(2)
    metric = left.radio("Metric", ["task", "pair"], horizontal=True)
    chosen = right.multiselect("Question types", QTYPES, default=QTYPES)
    if df["difficulty"].nunique() < 2:
        st.info("Only one difficulty level in this selection; widen the filter to see curves.")
    st.plotly_chart(figure_degradation(df, metric, chosen or QTYPES), width="stretch")
    c1, c2 = st.columns(2)
    c1.markdown("**By question type**")
    c1.plotly_chart(figure_grouped(breakdown(df, ["qtype"]), "qtype", "task_acc", "task accuracy"), width="stretch")
    c2.markdown("**By drawing style**")
    c2.plotly_chart(figure_grouped(breakdown(df, ["style"]), "style", "task_acc", "task accuracy"), width="stretch")
    if "severity" in df and df[df["condition"] == "image"]["severity"].nunique() > 1:
        st.markdown("**By degradation severity**")
        st.plotly_chart(figure_grouped(breakdown(df, ["severity"]), "severity", "task_acc", "task accuracy"),
                        width="stretch")


def show_necessity(df, head, audit_path):
    st.markdown("Two kinds of evidence that the image is required. **Model behavior** (below) comes from your runs; "
                "**design audits** come from the dataset itself.")
    chart = figure_headline(head, prior_reference(df))
    chart.update_layout(title="Accuracy with the evidence, without it, and with no image")
    st.plotly_chart(chart, width="stretch")
    abstain = head.assign(condition=head["condition"].map(CONDITION_LABEL))
    st.plotly_chart(px.bar(abstain, x="condition", y="abstain", color="model", barmode="group",
                           range_y=[0, 1.05], height=320, title="Abstention rate (the right answer when evidence is missing)"),
                    width="stretch")
    if not Path(audit_path).exists():
        st.info(f"Run `python -m vtf.necessity` to produce {audit_path} and see the design audits here.")
        return
    audit = read_json(audit_path, stamp(audit_path))
    st.subheader("Design audits on the dataset")
    prior = pd.DataFrame(audit["prior_only"]).T
    st.markdown("**1. A constant guess never gets a pair right**")
    st.dataframe(prior.style.format({"task_accuracy": "{:.0%}", "pair_accuracy": "{:.0%}", "uniform_chance": "{:.0%}"}))
    shallow = pd.DataFrame(audit["shallow_pixels"]).T
    st.markdown("**2. Counting coloured pixels does not solve the tasks** (pair-grouped cross-validation)")
    st.dataframe(shallow.style.format("{:.0%}"))
    occ = pd.DataFrame(audit["occlusion"]).T
    st.markdown("**3. Hiding the evidence makes the answer undetermined, hiding decoys does not**")
    st.dataframe(occ.style.format({"undetermined_when_evidence_hidden": "{:.0%}", "still_determined_when_decoys_hidden": "{:.0%}"}))
    loc = pd.DataFrame(audit["pair_localization"]).T
    st.markdown("**4. Base and twin images become pixel-identical once the edit is hidden**")
    st.dataframe(loc)
    figure = Path(audit_path).with_name("necessity_example.png")
    if figure.exists():
        st.image(str(figure), caption="Top: base and twin. Bottom: the same pair with the edited doors hidden.")


def show_failures(df, tasks, tasks_path):
    tax = taxonomy(df)
    if tax.empty:
        st.success("No wrong image-condition answers in this selection.")
        return
    st.plotly_chart(figure_taxonomy(tax.groupby(["model", "mistake"])["count"].sum().reset_index()), width="stretch")
    st.markdown("**Browse individual mistakes**")
    wrong = df[(df["condition"] == "image") & (~df["correct"]) & df["mistake"].notna()]
    c1, c2 = st.columns(2)
    kinds = c1.multiselect("Mistake type", sorted(wrong["mistake"].unique()), default=[])
    questions = c2.multiselect("Question type", sorted(wrong["qtype"].unique()), default=[])
    if kinds:
        wrong = wrong[wrong["mistake"].isin(kinds)]
    if questions:
        wrong = wrong[wrong["qtype"].isin(questions)]
    if wrong.empty:
        st.info("Nothing matches.")
        return
    table = wrong[["model", "task_id", "qtype", "answer", "parsed", "mistake", "style"]].reset_index(drop=True)
    st.dataframe(table, width="stretch", hide_index=True, height=220)
    picked = st.selectbox("Inspect", range(len(table)), format_func=lambda i: f"{table.loc[i, 'task_id']}  ({table.loc[i, 'model']})")
    row = wrong.iloc[picked]
    if row["task_id"] not in tasks:
        st.warning("This task is not in the loaded tasks file, so the plan cannot be drawn.")
        return
    task = tasks[row["task_id"]]
    twin_id = task.pair_id + ("-twin" if task.role == "base" else "-base")
    twin_row = df[(df["model"] == row["model"]) & (df["task_id"] == twin_id) & (df["condition"] == "image") & (df["style"] == row["style"])]
    left, right = st.columns(2)
    left.image(picture(tasks_path, stamp(tasks_path), task.id, row["style"], row["severity"], row["clutter"], False),
               caption=f"{task.role}: correct answer {task.answer!r}, model said {row['parsed']!r}")
    if twin_id in tasks:
        verdict = "no response" if twin_row.empty else f"model said {twin_row.iloc[0]['parsed']!r}"
        right.image(picture(tasks_path, stamp(tasks_path), twin_id, row["style"], row["severity"], row["clutter"], False),
                    caption=f"counterpart: correct answer {tasks[twin_id].answer!r}, {verdict}")
    st.markdown(f"**Question:** {task.question}")
    st.markdown(f"**Mistake:** {row['mistake']}")
    with st.expander("Model response"):
        st.text(row["response"])


def show_dataset(tasks, tasks_path, pixel_paths):
    if not tasks:
        st.info("Load a tasks file in the sidebar to see the dataset.")
        return
    c = st.columns(3)
    pairs = group_by_pair(list(tasks.values()))
    c[0].metric("Tasks", len(tasks))
    c[1].metric("Counterfactual pairs", len(pairs))
    c[2].metric("Question types", len({t.qtype for t in tasks.values()}))
    levels, answers = figure_dataset(tasks)
    st.plotly_chart(levels, width="stretch")
    st.markdown("**Answer balance**: yes/no questions are exactly 50/50 because each pair flips the answer.")
    st.plotly_chart(answers, width="stretch")
    st.subheader("Independent validation")
    shown = False
    for label, path in pixel_paths:
        if Path(path).exists():
            rows = pd.DataFrame(read_json(path, stamp(path)))
            table = rows.groupby("qtype")["ok"].agg(["sum", "count"]).rename(columns={"sum": "matches", "count": "tasks"})
            table["agreement"] = table["matches"] / table["tasks"]
            st.markdown(f"**{label}**: the image-only pixel reader reproduces the oracle answer "
                        f"{int(rows['ok'].sum())}/{len(rows)} times.")
            st.dataframe(table.style.format({"agreement": "{:.0%}"}))
            shown = True
    if not shown:
        st.info("Run `python -m vtf.validate` to produce pixel-check results.")
    st.subheader("Explore a pair")
    pair_id = st.selectbox("Pair", sorted(pairs))
    style = st.selectbox("Style", ["cad", "sketch", "scan", "photo"])
    severity = st.slider("Severity", 0.0, 1.0, 0.4, 0.1)
    cols = st.columns(2)
    for col, role in zip(cols, ("base", "twin")):
        task = pairs[pair_id][role]
        col.image(picture(tasks_path, stamp(tasks_path), task.id, style, severity, 0.3, False),
                  caption=f"{role}: answer {task.answer!r}")
    st.markdown(f"**Question:** {pairs[pair_id]['base'].question}")
    st.caption(f"Edit that creates the twin: {pairs[pair_id]['twin'].edit}")


def main():
    st.set_page_config(page_title="Visual Task Factory", layout="wide")
    st.title("Visual Task Factory: can a model escape the building?")
    st.caption("Synthetic floor plans with provable answers, counterfactual pairs, and independent validation.")

    with st.sidebar:
        st.header("Data")
        results_dir = st.text_input("Results folder", default_results())
        tasks_path = st.text_input("Tasks file", "data/tasks.jsonl")
        audit_path = st.text_input("Necessity audit", "data/necessity.json")

    files = list(Path(results_dir).glob("*.jsonl"))
    tasks = read_tasks(tasks_path, stamp(tasks_path)) if Path(tasks_path).exists() else {}
    pixel_paths = [("Clean render", "data/pixel_check.json"), ("With furniture clutter", "data/pixel_check_clutter.json")]

    if not files:
        st.info("No results yet. Run an evaluation, then reload:\n\n"
                "`python -m vtf.evaluate --model <provider>:<model-id> --limit 40`")
        show_dataset(tasks, tasks_path, pixel_paths)
        return

    df = read_results(results_dir, sum(stamp(f) for f in files))
    with st.sidebar:
        st.header("Filters")
        models = st.multiselect("Models", sorted(df["model"].unique()), default=sorted(df["model"].unique()))
        styles = st.multiselect("Drawing styles", sorted(df[df["condition"] == "image"]["style"].unique()),
                                default=sorted(df[df["condition"] == "image"]["style"].unique()))
        qtypes = st.multiselect("Question types", QTYPES, default=QTYPES)
        lo, hi = float(df["difficulty"].min()), float(df["difficulty"].max())
        levels = st.slider("Difficulty", lo, hi, (lo, hi)) if lo < hi else (lo, hi)
        errors = int(df["api_error"].sum())
        if errors:
            st.caption(f"{errors} responses failed with API errors and are excluded.")

    view = apply_filters(df, models or list(df["model"].unique()), styles, qtypes or QTYPES, levels)
    if view.empty:
        st.warning("The current filters leave no results.")
        return
    head = headline(view)
    tabs = st.tabs(["Overview", "Degradation", "Necessity", "Failures", "Dataset & validation"])
    with tabs[0]:
        show_overview(view, head)
    with tabs[1]:
        show_degradation(view)
    with tabs[2]:
        show_necessity(view, head, audit_path)
    with tabs[3]:
        show_failures(view, tasks, tasks_path)
    with tabs[4]:
        show_dataset(tasks, tasks_path, pixel_paths)
