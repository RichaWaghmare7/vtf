import argparse
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

QTYPES = ["reach", "nearest", "count", "accessible"]
PAIR_KEY = ["model", "condition", "style", "severity", "clutter", "pair_id", "qtype", "difficulty"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def load_results(folder):
    rows = []
    for path in sorted(Path(folder).glob("*.jsonl")):
        with open(path) as f:
            rows += [json.loads(line) for line in f if line.strip()]
    return pd.DataFrame(rows)


def rate(series):
    k, n = int(series.sum()), int(series.count())
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "acc": k / n if n else float("nan"), "lo": lo, "hi": hi}


def pair_frame(df):
    grouped = df.groupby(PAIR_KEY, dropna=False)["correct"].agg(both="all", seen="count").reset_index()
    return grouped[grouped["seen"] == 2].rename(columns={"both": "correct"})


def headline(df):
    pairs = pair_frame(df)
    out = []
    for model in sorted(df["model"].unique()):
        for condition in ("image", "occluded", "blind"):
            part = df[(df["model"] == model) & (df["condition"] == condition)]
            if part.empty:
                continue
            pp = pairs[(pairs["model"] == model) & (pairs["condition"] == condition)]
            t, p = rate(part["correct"]), rate(pp["correct"])
            out.append({"model": model, "condition": condition, "tasks": t["n"], "task_acc": t["acc"],
                        "task_lo": t["lo"], "task_hi": t["hi"], "pairs": p["n"], "pair_acc": p["acc"],
                        "pair_lo": p["lo"], "pair_hi": p["hi"], "abstain": part["abstained"].mean()})
    if not out:
        return pd.DataFrame(columns=["model", "condition", "tasks", "task_acc", "task_lo", "task_hi",
                                     "pairs", "pair_acc", "pair_lo", "pair_hi", "abstain"])
    return pd.DataFrame(out)


def breakdown(df, by, condition="image"):
    pairs = pair_frame(df)
    base = df[df["condition"] == condition]
    pbase = pairs[pairs["condition"] == condition]
    out = []
    for keys, part in base.groupby(["model", *by], dropna=False):
        keys = keys if isinstance(keys, tuple) else (keys,)
        mask = (pbase["model"] == keys[0])
        for col, val in zip(by, keys[1:]):
            mask &= pbase[col] == val
        t, p = rate(part["correct"]), rate(pbase[mask]["correct"])
        out.append(dict(zip(["model", *by], keys)) | {"task_acc": t["acc"], "task_lo": t["lo"], "task_hi": t["hi"],
                                                      "n": t["n"], "pair_acc": p["acc"], "pairs": p["n"]})
    columns = ["model", *by, "task_acc", "task_lo", "task_hi", "n", "pair_acc", "pairs"]
    return pd.DataFrame(out, columns=columns)


def prior_reference(df):
    image = df[df["condition"] == "image"].drop_duplicates("task_id")
    accs = []
    for q in QTYPES:
        part = image[image["qtype"] == q]
        if len(part):
            accs.append(part["answer"].value_counts(normalize=True).iloc[0])
    return sum(accs) / len(accs) if accs else 0.0


def taxonomy(df):
    wrong = df[(df["condition"] == "image") & (~df["correct"]) & (~df["api_error"]) & df["mistake"].notna()]
    return wrong.groupby(["model", "qtype", "mistake"]).size().reset_index(name="count").sort_values(
        ["model", "qtype", "count"], ascending=[True, True, False])


def fmt(p, lo=None, hi=None):
    if p != p:
        return "n/a"
    text = f"{p:.0%}"
    return f"{text} ({lo:.0%}-{hi:.0%})" if lo is not None else text


def md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def plot_degradation(df, path):
    data = breakdown(df, ["qtype", "difficulty"])
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharey=True)
    for ax, q in zip(axes.flat, QTYPES):
        for model, part in data[data["qtype"] == q].groupby("model"):
            part = part.sort_values("difficulty")
            err = [part["task_acc"] - part["task_lo"], part["task_hi"] - part["task_acc"]]
            line = ax.errorbar(part["difficulty"], part["task_acc"], yerr=err, marker="o", capsize=3, label=f"{model}")
            ax.plot(part["difficulty"], part["pair_acc"], "--", color=line[0].get_color(), alpha=0.7)
        ax.set_title(q)
        ax.set_xlabel("difficulty dial")
        ax.set_ylim(0, 1.05)
        ax.grid(alpha=0.3)
    axes[0][0].set_ylabel("accuracy (solid=task, dashed=pair)")
    axes[0][0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_necessity(df, path):
    head = headline(df)
    models = sorted(head["model"].unique())
    if not models:
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.text(0.5, 0.5, "No scored responses", ha="center", va="center")
        ax.set_axis_off()
        fig.tight_layout()
        fig.savefig(path, dpi=130)
        plt.close(fig)
        return
    conditions = ["image", "occluded", "blind"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    width = 0.8 / len(models)
    for i, model in enumerate(models):
        vals = []
        for c in conditions:
            row = head[(head["model"] == model) & (head["condition"] == c)]
            vals.append(row["task_acc"].iloc[0] if len(row) else 0)
        ax.bar([x + i * width for x in range(len(conditions))], vals, width, label=model)
    ax.axhline(prior_reference(df), color="grey", linestyle=":", label="best constant guess")
    ax.set_xticks([x + width * (len(models) - 1) / 2 for x in range(len(conditions))])
    ax.set_xticklabels(["image", "evidence hidden", "no image"])
    ax.set_ylabel("task accuracy")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_taxonomy(tax, path):
    if tax.empty:
        return
    table = tax.groupby(["model", "mistake"])["count"].sum().unstack(fill_value=0)
    ax = table.plot(kind="barh", stacked=True, figsize=(10, 4 + 0.4 * len(table)), colormap="tab20")
    ax.set_xlabel("wrong answers")
    ax.legend(fontsize=7, bbox_to_anchor=(1.01, 1), loc="upper left")
    ax.figure.tight_layout()
    ax.figure.savefig(path, dpi=130)
    plt.close(ax.figure)


def write_report(df, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    errors = int(df["api_error"].sum())
    df = df[~df["api_error"]]
    head = headline(df)
    by_q, by_d, by_s = breakdown(df, ["qtype"]), breakdown(df, ["difficulty"]), breakdown(df, ["style"])
    tax = taxonomy(df)

    parts = ["# Evaluation report", f"{len(df)} scored responses ({errors} API errors excluded).", "",
             "## Headline: does the model need the image, and does it use it?",
             md_table(["model", "condition", "task acc (95% CI)", "pair acc (95% CI)", "abstained"],
                      [[r.model, r.condition, fmt(r.task_acc, r.task_lo, r.task_hi), fmt(r.pair_acc, r.pair_lo, r.pair_hi),
                        fmt(r.abstain)] for r in head.itertuples()]),
             f"\nBest constant guess, macro over question types: {prior_reference(df):.0%}. "
             "Under 'evidence hidden' and 'no image' a calibrated model abstains; accuracy there should sit at or below the constant-guess line.",
             "", "## By question type (image condition)",
             md_table(["model", "question", "task acc (95% CI)", "pair acc", "n"],
                      [[r.model, r.qtype, fmt(r.task_acc, r.task_lo, r.task_hi), fmt(r.pair_acc), r.n] for r in by_q.itertuples()]),
             "", "## By difficulty dial (image condition)",
             md_table(["model", "difficulty", "task acc (95% CI)", "pair acc", "n"],
                      [[r.model, r.difficulty, fmt(r.task_acc, r.task_lo, r.task_hi), fmt(r.pair_acc), r.n]
                       for r in by_d.sort_values(["model", "difficulty"]).itertuples()]),
             "", "## By drawing style (image condition)",
             md_table(["model", "style", "task acc (95% CI)", "pair acc", "n"],
                      [[r.model, r.style, fmt(r.task_acc, r.task_lo, r.task_hi), fmt(r.pair_acc), r.n] for r in by_s.itertuples()]),
             "", "## Failure taxonomy (wrong image-condition answers)",
             md_table(["model", "question", "mistake", "count"], [[r.model, r.qtype, r.mistake, r.count] for r in tax.itertuples()])]
    (out / "report.md").write_text("\n".join(parts) + "\n")
    head.to_csv(out / "headline.csv", index=False)
    plot_degradation(df, out / "degradation.png")
    plot_necessity(df, out / "necessity.png")
    plot_taxonomy(tax, out / "taxonomy.png")
    return head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="report")
    args = ap.parse_args()
    df = load_results(args.results)
    if df.empty:
        raise SystemExit(f"no results found in {args.results}")
    head = write_report(df, args.out)
    print(head[["model", "condition", "tasks", "task_acc", "pairs", "pair_acc", "abstain"]].round(2).to_string(index=False))
    print(f"report written to {args.out}/")


if __name__ == "__main__":
    main()
