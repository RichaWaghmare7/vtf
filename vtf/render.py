import argparse
import io
import json
import math
import random
import zlib
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import cairosvg
import cv2
import numpy as np
from PIL import Image

from .spec import DoorState, FloorPlanSpec, RoomKind
from .tasks import Task

MARGIN = 3.5
FONT = "DejaVu Sans, Arial, sans-serif"
STYLES = ("cad", "sketch", "scan", "photo")

PAPER = {"cad": "#ffffff", "sketch": "#f6efdc", "scan": "#ffffff", "photo": "#fbfaf6"}
INK = {"cad": "#141414", "sketch": "#2d2a26", "scan": "#000000", "photo": "#1a1a1a"}
HIGHLIGHT = "#ffd54a"
EXIT_GREEN = "#1b8f4d"
BLOCK_RED = "#d12c2c"
LOCK_ORANGE = "#e8820c"
PERSON_BLUE = "#1a4fd6"
FURNITURE = "#8d8d8d"
WALL_M = 0.22


@dataclass
class RenderConfig:
    style: str = "cad"
    severity: float = 0.0
    clutter: float = 0.0
    rotation: float = 0.0
    px_per_m: int = 36
    seed: int = 0
    occlude: tuple = ()


class Sheet:
    def __init__(self, spec, cfg, rng):
        self.cfg, self.rng, self.parts = cfg, rng, []
        self.px = cfg.px_per_m
        self.w = round((spec.width + 2 * MARGIN) * self.px)
        self.h = round((spec.height + 2 * MARGIN) * self.px)
        self.paper = PAPER[cfg.style]
        self.ink = INK[cfg.style]
        self.jitter = 0.035 * (0.6 + cfg.severity) if cfg.style == "sketch" else 0.0

    def at(self, x, y):
        return (x + MARGIN) * self.px, (y + MARGIN) * self.px

    def add(self, markup):
        self.parts.append(markup)

    def line(self, p, q, color, width_m, cap="square", wobble=True):
        x1, y1 = self.at(*p)
        x2, y2 = self.at(*q)
        stroke = width_m * self.px
        if not (self.jitter and wobble):
            self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                     f'stroke="{color}" stroke-width="{stroke:.1f}" stroke-linecap="{cap}"/>')
            return
        reach = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / reach, (y2 - y1) / reach
        over = self.rng.uniform(0, self.jitter * self.px * 3)
        x1, y1, x2, y2 = x1 - ux * over, y1 - uy * over, x2 + ux * over, y2 + uy * over
        steps = max(2, int(reach / (self.px * 0.9)))
        pts = []
        for i in range(steps + 1):
            t = i / steps
            sway = self.rng.gauss(0, self.jitter * self.px)
            pts.append((x1 + (x2 - x1) * t - uy * sway, y1 + (y2 - y1) * t + ux * sway))
        path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        self.add(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{stroke:.1f}" '
                 f'stroke-linecap="round" stroke-linejoin="round"/>')

    def text(self, x, y, content, size_m, color=None, bold=False, anchor="middle", halo=True):
        px, py = self.at(x, y)
        size = size_m * self.px
        weight = "bold" if bold else "normal"
        body = escape(content)
        if halo:
            self.add(f'<text x="{px:.1f}" y="{py:.1f}" font-family="{FONT}" font-size="{size:.1f}" '
                     f'font-weight="{weight}" text-anchor="{anchor}" fill="none" stroke="{self.paper}" '
                     f'stroke-width="{size * 0.35:.1f}" stroke-linejoin="round">{body}</text>')
        self.add(f'<text x="{px:.1f}" y="{py:.1f}" font-family="{FONT}" font-size="{size:.1f}" '
                 f'font-weight="{weight}" text-anchor="{anchor}" fill="{color or self.ink}">{body}</text>')

    def rect(self, x, y, w, h, fill="none", stroke="none", stroke_m=0.0, opacity=1.0):
        px, py = self.at(x, y)
        self.add(f'<rect x="{px:.1f}" y="{py:.1f}" width="{w * self.px:.1f}" height="{h * self.px:.1f}" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_m * self.px:.1f}" opacity="{opacity}"/>')

    def circle(self, x, y, r_m, fill="none", stroke="none", stroke_m=0.0):
        px, py = self.at(x, y)
        self.add(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r_m * self.px:.1f}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{stroke_m * self.px:.1f}"/>')

    def polygon(self, points, fill):
        coords = " ".join("{:.1f},{:.1f}".format(*self.at(*p)) for p in points)
        self.add(f'<polygon points="{coords}" fill="{fill}"/>')

    def svg(self):
        body = "\n".join(self.parts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}"><rect width="100%" height="100%" fill="{self.paper}"/>{body}</svg>')


def draw_cross(sh, x, y, reach):
    sh.line((x - reach, y - reach), (x + reach, y + reach), BLOCK_RED, 0.16, cap="butt", wobble=False)
    sh.line((x - reach, y + reach), (x + reach, y - reach), BLOCK_RED, 0.16, cap="butt", wobble=False)


def draw_padlock(sh, x, y):
    sh.rect(x - 0.2, y - 0.05, 0.4, 0.3, fill=LOCK_ORANGE)
    sh.add('<path d="M {:.1f} {:.1f} a {:.1f} {:.1f} 0 0 1 {:.1f} 0" fill="none" stroke="{}" stroke-width="{:.1f}"/>'.format(
        sh.at(x - 0.12, y - 0.05)[0], sh.at(x - 0.12, y - 0.05)[1], 0.12 * sh.px, 0.14 * sh.px,
        0.24 * sh.px, LOCK_ORANGE, 0.06 * sh.px))


def draw_arrow(sh, x, y, dx, dy, length):
    tip = (x + dx * length, y + dy * length)
    sh.line((x, y), tip, EXIT_GREEN, 0.14, cap="butt", wobble=False)
    nx_, ny_ = -dy, dx
    head = [tip, (tip[0] - dx * 0.4 + nx_ * 0.25, tip[1] - dy * 0.4 + ny_ * 0.25),
            (tip[0] - dx * 0.4 - nx_ * 0.25, tip[1] - dy * 0.4 - ny_ * 0.25)]
    sh.polygon(head, EXIT_GREEN)


def outward(spec, door):
    if door.wall == "v":
        return (-1, 0) if door.x < spec.width / 2 else (1, 0)
    return (0, -1) if door.y < spec.height / 2 else (0, 1)


def draw_door(sh, spec, door, show_width):
    half = door.width / 2
    if door.wall == "v":
        a, b, normal = (door.x, door.y - half), (door.x, door.y + half), (1, 0)
    else:
        a, b, normal = (door.x - half, door.y), (door.x + half, door.y), (0, 1)

    sh.line(a, b, sh.paper, WALL_M * 2.6, cap="butt", wobble=False)
    if door.state == DoorState.blocked:
        sh.line(a, b, BLOCK_RED, WALL_M * 1.2, cap="butt", wobble=False)
        draw_cross(sh, door.x, door.y, min(door.width, 1.0) * 0.45 + 0.1)
    elif door.state == DoorState.locked:
        sh.line(a, b, LOCK_ORANGE, WALL_M * 1.2, cap="butt", wobble=False)
        draw_padlock(sh, door.x, door.y - 0.15 if door.wall == "v" else door.y + 0.35)
    elif door.is_exit:
        sh.line(a, b, EXIT_GREEN, WALL_M * 1.3, cap="butt", wobble=False)

    for p in (a, b):
        sh.line((p[0] - normal[0] * 0.18, p[1] - normal[1] * 0.18),
                (p[0] + normal[0] * 0.18, p[1] + normal[1] * 0.18), sh.ink, WALL_M * 0.6, cap="butt", wobble=False)

    inward = tuple(-c for c in outward(spec, door)) if door.is_exit else normal
    if door.is_exit:
        dx, dy = outward(spec, door)
        long_way = 1.1 if dx or door.y < spec.height / 2 else 0.8
        draw_arrow(sh, door.x + dx * 0.15, door.y + dy * 0.15, dx, dy, long_way)
        if dx:
            sh.text(door.x + dx * (long_way + 0.3), door.y + 0.17, door.label.upper(), 0.5, EXIT_GREEN,
                    bold=True, anchor="end" if dx < 0 else "start")
        else:
            sh.text(door.x, door.y + dy * (long_way + 0.55) + (0.17 if dy > 0 else 0), door.label.upper(),
                    0.5, EXIT_GREEN, bold=True)
    if show_width:
        off = 0.95 if door.wall == "v" else 0.62
        sh.text(door.x + inward[0] * off, door.y + inward[1] * off + 0.15, f"{door.width:.1f} m", 0.4)


def draw_person(sh, x, y):
    sh.circle(x, y - 0.38, 0.17, fill=PERSON_BLUE)
    sh.add('<path d="M {:.1f} {:.1f} L {:.1f} {:.1f} L {:.1f} {:.1f} Z" fill="{}"/>'.format(
        *sh.at(x, y - 0.2), *sh.at(x - 0.3, y + 0.35), *sh.at(x + 0.3, y + 0.35), PERSON_BLUE))


def scatter_furniture(sh, spec, amount, rng):
    if amount <= 0:
        return
    spots = [(d.x, d.y) for d in spec.doors]
    for room in spec.rooms:
        if room.kind == RoomKind.corridor:
            continue
        cx, cy = room.center
        for _ in range(round(amount * 3)):
            w, h = rng.uniform(0.6, 1.4), rng.uniform(0.5, 1.1)
            x = rng.uniform(room.x + 0.5, room.x + room.w - 0.5 - w) if room.w > w + 1 else None
            y = rng.uniform(room.y + 0.5, room.y + room.h - 0.5 - h) if room.h > h + 1 else None
            if x is None or y is None:
                continue
            mid = (x + w / 2, y + h / 2)
            if math.dist(mid, (cx, cy)) < 1.4 or any(math.dist(mid, s) < 1.5 for s in spots):
                continue
            if rng.random() < 0.3:
                sh.circle(*mid, min(w, h) / 2, stroke=FURNITURE, stroke_m=0.05)
            else:
                sh.rect(x, y, w, h, stroke=FURNITURE, stroke_m=0.05)


def draw_chrome(sh, spec, clutter):
    y = spec.height + 2.35
    sh.line((0, y), (5, y), sh.ink, 0.1, cap="butt", wobble=False)
    for x in (0, 2.5, 5):
        sh.line((x, y - 0.2), (x, y + 0.2), sh.ink, 0.07, cap="butt", wobble=False)
    sh.text(2.5, y - 0.35, "5 m", 0.42)

    ly = spec.height + 3.0
    start = max(spec.width - 15.5, 6.5)
    draw_cross(sh, start, ly - 0.15, 0.22)
    sh.text(start + 0.5, ly, "blocked", 0.4, anchor="start")
    draw_padlock(sh, start + 4.6, ly - 0.3)
    sh.text(start + 5.1, ly, "locked", 0.4, anchor="start")
    draw_arrow(sh, start + 8.4, ly - 0.15, 1, 0, 0.9)
    sh.text(start + 9.6, ly, "exit", 0.4, anchor="start")
    draw_person(sh, start + 12.0, ly - 0.05)
    sh.text(start + 12.5, ly, "person", 0.4, anchor="start")
    if clutter > 0:
        sh.rect(start - 5.2, ly - 0.4, 0.6, 0.45, stroke=FURNITURE, stroke_m=0.05)
        sh.text(start - 4.4, ly, "furniture", 0.4, anchor="start")


def draw_plan(spec: FloorPlanSpec, cfg: RenderConfig, show_widths: bool, rng) -> Image.Image:
    sh = Sheet(spec, cfg, rng)
    for room in spec.rooms:
        if room.id == spec.start_room:
            sh.rect(room.x, room.y, room.w, room.h, fill=HIGHLIGHT)
    scatter_furniture(sh, spec, cfg.clutter, rng)
    for room in spec.rooms:
        corners = [(room.x, room.y), (room.x + room.w, room.y), (room.x + room.w, room.y + room.h), (room.x, room.y + room.h)]
        for p, q in zip(corners, corners[1:] + corners[:1]):
            sh.line(p, q, sh.ink, WALL_M)
        cx, cy = room.center
        drop = 0.9 if room.id == spec.start_room else 0.15
        sh.text(cx, cy + drop, room.label, 0.45, halo=room.id != spec.start_room)
    for door in spec.doors:
        draw_door(sh, spec, door, show_widths)
    if spec.start_room:
        draw_person(sh, *spec.room(spec.start_room).center)
    for door_id in cfg.occlude:
        d = spec.door(door_id)
        sh.rect(d.x - 1.8, d.y - 1.8, 3.6, 3.6, fill="#8a8a8a")
        sh.text(d.x, d.y + 0.4, "?", 1.2, "#ffffff", bold=True, halo=False)
    draw_chrome(sh, spec, cfg.clutter)
    png = cairosvg.svg2png(bytestring=sh.svg().encode("utf-8"))
    return Image.open(io.BytesIO(png)).convert("RGB")


def gaussian_noise(arr, sigma, nrng):
    return arr + nrng.normal(0, sigma, arr.shape) if sigma > 0 else arr


def soften(arr, sigma):
    return cv2.GaussianBlur(arr, (0, 0), sigma) if sigma > 0.05 else arr


def vignette(arr, strength):
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
    return arr * (1 - strength * np.clip(dist - 0.4, 0, None) ** 2)[..., None]


def rotate(arr, degrees, fill):
    if abs(degrees) < 0.01:
        return arr
    h, w = arr.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), degrees, 1.0)
    return cv2.warpAffine(arr, matrix, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=[float(c) for c in fill])


def jpeg_roundtrip(arr, quality):
    ok, buf = cv2.imencode(".jpg", np.clip(arr, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR).astype(np.float32)


def photo_look(arr, sev, nrng):
    h, w = arr.shape[:2]
    pad = int(0.07 * w)
    wall = np.full((h + 2 * pad, w + 2 * pad, 3), (150, 146, 138), np.float32)
    wall[pad:pad + h, pad:pad + w] = arr
    H, W = wall.shape[:2]
    shake = (0.015 + 0.06 * sev) * W
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    dst = src + nrng.uniform(-shake, shake, src.shape).astype(np.float32)
    wall = cv2.warpPerspective(wall, cv2.getPerspectiveTransform(src, dst), (W, H),
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(120, 118, 112))
    gradient = np.linspace(1.0 - 0.28 * sev, 1.0, W)[None, :, None]
    wall = wall * gradient
    if sev > 0.25:
        yy, xx = np.mgrid[0:H, 0:W]
        gx, gy = nrng.uniform(0.2, 0.8) * W, nrng.uniform(0.2, 0.8) * H
        glare = np.exp(-(((xx - gx) / (0.12 * W)) ** 2 + ((yy - gy) / (0.09 * H)) ** 2))
        wall = wall + (110 * sev) * glare[..., None]
    wall = soften(wall, 0.7 + 1.4 * sev)
    wall = gaussian_noise(wall, 3 + 9 * sev, nrng)
    return jpeg_roundtrip(wall, 92 - 40 * sev)


def scan_look(arr, sev, nrng):
    gray = arr.mean(axis=2, keepdims=True).repeat(3, axis=2)
    gray = rotate(gray, nrng.uniform(-1, 1) * (0.6 + 2.0 * sev), (250, 250, 250))
    gray = np.clip((gray - 128) * (1.15 + 0.5 * sev) + 128, 0, 255)
    specks = nrng.random(gray.shape[:2]) < 0.0008 * (1 + 6 * sev)
    gray[specks] = 40
    gray = soften(gray, 0.5 + 0.9 * sev)
    gray = vignette(gray, 0.35 * sev)
    return gaussian_noise(gray, 4 + 8 * sev, nrng)


def finish(img, cfg):
    nrng = np.random.default_rng(cfg.seed)
    arr = np.asarray(img).astype(np.float32)
    sev = cfg.severity
    if cfg.style == "cad":
        arr = soften(gaussian_noise(arr, 6 * sev, nrng), 1.0 * sev)
    elif cfg.style == "sketch":
        grain = soften(nrng.normal(0, 1, arr.shape[:2]).astype(np.float32), 1.5)[..., None] * (14 + 18 * sev)
        arr = soften(arr + grain, 0.4 + 0.8 * sev)
    elif cfg.style == "scan":
        arr = scan_look(arr, sev, nrng)
    elif cfg.style == "photo":
        arr = photo_look(arr, sev, nrng)
    if cfg.rotation:
        arr = rotate(arr, cfg.rotation, arr[0, 0])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def render_spec(spec: FloorPlanSpec, cfg: RenderConfig, show_widths=False) -> Image.Image:
    rng = random.Random(cfg.seed)
    return finish(draw_plan(spec, cfg, show_widths, rng), cfg)


def render_clean(spec: FloorPlanSpec, show_widths=False, px_per_m=36) -> Image.Image:
    return draw_plan(spec, RenderConfig(px_per_m=px_per_m), show_widths, random.Random(0))


def render_task(task: Task, cfg: RenderConfig) -> Image.Image:
    return render_spec(task.spec, cfg, task.render_hints.get("label_door_widths", False))


def pair_seed(pair_id):
    return zlib.crc32(pair_id.encode())


def render_dataset(tasks_path, out_dir, styles, severity, clutter, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with open(tasks_path) as f:
        tasks = [Task.model_validate_json(line) for line in f if line.strip()]
    for task in tasks[:limit]:
        for style in styles:
            cfg = RenderConfig(style=style, severity=severity, clutter=clutter, seed=pair_seed(task.pair_id))
            name = f"{task.id}.{style}.png"
            render_task(task, cfg).save(out / name)
            rows.append({"task_id": task.id, "image": name, "style": style, "severity": severity,
                         "clutter": clutter, "seed": cfg.seed})
    with open(out / "manifest.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    return rows


def contact_sheet(task, severity, clutter, path):
    tiles = [render_task(task, RenderConfig(style=s, severity=severity, clutter=clutter,
                                            seed=pair_seed(task.pair_id), px_per_m=22)) for s in STYLES]
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 2, h * 2), "white")
    for i, tile in enumerate(tiles):
        sheet.paste(tile.resize((w, h)), ((i % 2) * w, (i // 2) * h))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="data/tasks.jsonl")
    ap.add_argument("--out", default="data/images")
    ap.add_argument("--styles", nargs="+", default=list(STYLES), choices=STYLES)
    ap.add_argument("--severity", type=float, default=0.4)
    ap.add_argument("--clutter", type=float, default=0.3)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--sheet", help="task id to render in all four styles as one contact sheet")
    args = ap.parse_args()

    if args.sheet:
        with open(args.tasks) as f:
            match = next(Task.model_validate_json(l) for l in f if f'"id":"{args.sheet}"' in l)
        contact_sheet(match, args.severity, args.clutter, Path(args.out) / "sheet.png" if Path(args.out).is_dir() else args.out)
        return
    rows = render_dataset(args.tasks, args.out, args.styles, args.severity, args.clutter, args.limit)
    print(f"rendered {len(rows)} images into {args.out}")


if __name__ == "__main__":
    main()
