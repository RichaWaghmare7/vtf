import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from .generate import PlanConfig, build_plan
from .oracle import best_escape
from .spec import DoorState

STATE_COLOR = {DoorState.open: "white", DoorState.locked: "#d9822b", DoorState.blocked: "#c0392b"}


def draw(spec, path):
    fig, ax = plt.subplots(figsize=(10, 7))
    for r in spec.rooms:
        fill = "#fff2b3" if r.id == spec.start_room else "#f4f4f4"
        ax.add_patch(Rectangle((r.x, r.y), r.w, r.h, facecolor=fill, edgecolor="black", lw=2.5))
        ax.text(*r.center, r.label, ha="center", va="center", fontsize=8)
    for d in spec.doors:
        half = d.width / 2
        xs, ys = ([d.x, d.x], [d.y - half, d.y + half]) if d.wall == "v" else ([d.x - half, d.x + half], [d.y, d.y])
        ax.plot(xs, ys, color="#2e9e5b" if d.is_exit else STATE_COLOR[d.state], lw=5, solid_capstyle="butt")
        if d.label:
            ax.text(d.x, d.y, d.label, fontsize=8, color="#2e9e5b", ha="center", va="center",
                    bbox=dict(facecolor="white", edgecolor="none", pad=1))
    escape = best_escape(spec)
    if escape:
        pts = [spec.room(r).center for r in escape.rooms]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], "--", color="#2b6fd9", lw=1.5)
    ax.set_xlim(-1.5, spec.width + 1.5)
    ax.set_ylim(spec.height + 1.5, -1.5)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, dpi=110, bbox_inches="tight")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--exits", type=int, default=2)
    ap.add_argument("--out", default="plan.png")
    args = ap.parse_args()
    draw(build_plan(PlanConfig(seed=args.seed, exits=args.exits)), args.out)
