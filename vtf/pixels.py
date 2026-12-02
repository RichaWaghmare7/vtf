import math
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations

import cv2
import networkx as nx
import numpy as np
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

GREEN = np.array([27, 143, 77])
RED = np.array([209, 44, 44])
ORANGE = np.array([232, 130, 12])
YELLOW = np.array([255, 213, 74])
ACCESS_CUTOFF = 0.85
SCALE_BAR_M = 5.0


@dataclass
class SeenDoor:
    x: float
    y: float
    wall: str
    width: float
    kind: str
    sides: tuple
    label: str | None = None


@dataclass
class Reading:
    ppm: float
    doors: list[SeenDoor]
    start_region: int
    start_at: tuple
    outside: int
    letters_found: int = 0
    notes: list[str] = field(default_factory=list)

    def routes(self, min_width=0.0):
        g = nx.DiGraph()
        g.add_node("start")
        by_region = {}
        for i, d in enumerate(self.doors):
            if d.kind not in ("open", "exit") or d.width < min_width:
                continue
            if d.kind == "exit":
                inside = next((s for s in d.sides if s != self.outside), None)
                if inside is not None:
                    by_region.setdefault(inside, []).append((f"exit:{i}", (d.x, d.y), True))
            else:
                for s in set(d.sides):
                    by_region.setdefault(s, []).append((f"door:{i}", (d.x, d.y), False))
        for region, members in by_region.items():
            if region == self.start_region:
                for node, spot, _ in members:
                    g.add_edge("start", node, length=math.dist(self.start_at, spot))
            for (n1, p1, e1), (n2, p2, e2) in combinations(members, 2):
                run = math.dist(p1, p2)
                if not e1:
                    g.add_edge(n1, n2, length=run)
                if not e2:
                    g.add_edge(n2, n1, length=run)
        lengths, paths = nx.single_source_dijkstra(g, "start", weight="length")
        found = [(lengths[n], paths[n]) for n in lengths if n.startswith("exit:")]
        return sorted(found, key=lambda item: item[0])

    def answer(self, qtype):
        if qtype == "reach":
            return "yes" if self.routes() else "no"
        if qtype == "accessible":
            return "yes" if self.routes(ACCESS_CUTOFF) else "no"
        found = self.routes()
        if not found:
            return None
        length, path = found[0]
        if qtype == "nearest":
            return self.doors[int(path[-1].split(":")[1])].label
        return str(len(path) - 1)


def measure_scale(gray):
    dark = (gray < 60).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    best = None
    for i in range(1, count):
        x, y, w, h, area = stats[i]
        if w >= 6 * h and w > gray.shape[1] * 0.05 and (best is None or y + h > best[1] + best[3]):
            best = (x, y, w, h, i)
    if best is None:
        raise ValueError("no scale bar found")
    x, y, w, h, i = best
    columns = (labels[y:y + h, x:x + w] == i).sum(axis=0)
    bar = np.median(columns)
    tall = columns > 1.5 * bar
    tick = int(np.argmin(tall)) if tall.any() and tall[0] else 0
    return (w - tick) / SCALE_BAR_M


def wall_mask(gray, ppm):
    size = int(0.15 * ppm) | 1
    dark = (gray < 60).astype(np.uint8)
    return cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((size, size), np.uint8))


def runs_along(walls, ppm, axis):
    reach = max(5, round(0.27 * ppm))
    kernel = np.ones((1, reach) if axis == "h" else (reach, 1), np.uint8)
    cleaned = cv2.morphologyEx(walls, cv2.MORPH_OPEN, kernel)
    count, _, stats, centroids = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
    return [(stats[i], centroids[i]) for i in range(1, count)]


def tick_center(dark, axis, level, lo, hi, thickness, ppm):
    reach = int(0.3 * ppm)
    lo, hi = max(lo, 0), max(hi, 1)
    if axis == "h":
        counts = dark[int(level) - reach:int(level) + reach + 1, lo:hi].sum(axis=0)
    else:
        counts = dark[lo:hi, int(level) - reach:int(level) + reach + 1].sum(axis=1)
    hits = np.where(counts > 1.25 * thickness)[0]
    return lo + hits.mean() if len(hits) else None


def gaps_in(walls, dark, ppm, axis):
    pieces = runs_along(walls, ppm, axis)
    cross = 1 if axis == "h" else 0
    along = 0 if axis == "h" else 1
    pieces.sort(key=lambda p: p[1][cross])
    lines, current = [], []
    for piece in pieces:
        if current and abs(piece[1][cross] - current[-1][1][cross]) > 0.12 * ppm:
            lines.append(current)
            current = []
        current.append(piece)
    lines.append(current)

    found = []
    for line in lines:
        spans = sorted(((s[along], s[along] + s[2 + along], c[cross], s[3 - along]) for s, c in line))
        for (a0, a1, level, thick), (b0, b1, _, _) in zip(spans, spans[1:]):
            gap = b0 - a1
            if not 0.5 * ppm <= gap <= 1.7 * ppm:
                continue
            back = int(0.16 * ppm)
            left = tick_center(dark, axis, level, int(a1) - back, int(a1) + 1, thick, ppm)
            right = tick_center(dark, axis, level, int(b0), int(b0) + back + 1, thick, ppm)
            found.append((level, a1, b0, left, right))
    return found


def classify_door(rgb, cx, cy, ppm):
    r = max(2, int(0.05 * ppm))
    patch = rgb[int(cy) - r:int(cy) + r + 1, int(cx) - r:int(cx) + r + 1].reshape(-1, 3).mean(axis=0)
    options = {"blocked": RED, "locked": ORANGE, "exit": GREEN}
    name, dist = min(((n, np.linalg.norm(patch - c)) for n, c in options.items()), key=lambda t: t[1])
    return name if dist < 70 else "open"


@lru_cache(maxsize=4)
def letter_templates(ppm):
    path = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold"))
    font = ImageFont.truetype(path, max(8, int(0.5 * ppm)))
    out = {}
    for letter in "ABCDEFGH":
        canvas = Image.new("L", (200, 200), 255)
        ImageDraw.Draw(canvas).text((40, 40), letter, font=font, fill=0)
        ink = np.asarray(canvas) < 160
        ys, xs = np.where(ink)
        out[letter] = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return out


def overlap_score(a, b, size=24):
    a = cv2.resize(a.astype(np.float32), (size, size), interpolation=cv2.INTER_AREA) > 0.5
    b = cv2.resize(b.astype(np.float32), (size, size), interpolation=cv2.INTER_AREA) > 0.5
    union = np.logical_or(a, b).sum()
    return np.logical_and(a, b).sum() / union if union else 0.0


def read_exit_letters(rgb, doors, ppm, outside):
    green = (np.linalg.norm(rgb.astype(np.float32) - GREEN, axis=2) < 90).astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(green, connectivity=8)
    glyphs = []
    for i in range(1, count):
        x, y, w, h, _ = stats[i]
        if 0.28 * ppm <= h <= 0.5 * ppm and 0.2 * ppm <= w <= 0.55 * ppm:
            glyphs.append((centroids[i], labels[y:y + h, x:x + w] == i))
    templates = letter_templates(round(ppm))
    found = 0
    for door in doors:
        if outside not in door.sides:
            continue
        best = (0.0, None)
        for center, shape in glyphs:
            if math.dist((center[0] / ppm, center[1] / ppm), (door.x, door.y)) > 3.4:
                continue
            ranked = max(((overlap_score(shape, t), letter) for letter, t in templates.items()))
            if ranked[1] in "ABCD" and ranked[0] > best[0]:
                best = ranked
        if best[1] and best[0] >= 0.55:
            door.label = f"Exit {best[1]}"
            found += 1
    return found


def read_plan(image: Image.Image) -> Reading:
    rgb = np.asarray(image.convert("RGB"))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    ppm = measure_scale(gray)
    walls = wall_mask(gray, ppm)
    dark = (gray < 60).astype(np.uint8)

    raw = [(axis, *item) for axis in ("h", "v") for item in gaps_in(walls, dark, ppm, axis)]
    offsets = [a1 - left for _, _, a1, _, left, _ in raw if left is not None]
    offsets += [right - b0 for _, _, _, b0, _, right in raw if right is not None]
    half_tick = float(np.median(offsets)) if offsets else 0.066 * ppm

    doors = []
    for axis, level, a1, b0, left, right in raw:
        left = a1 - half_tick if left is None else left
        right = b0 + half_tick if right is None else right
        mid, span = (left + right) / 2, right - left
        cx, cy = (mid, level) if axis == "h" else (level, mid)
        doors.append(SeenDoor(cx / ppm, cy / ppm, axis, span / ppm, classify_door(rgb, cx, cy, ppm), ()))

    seal = np.zeros_like(walls)
    for d in doors:
        half = d.width * ppm / 2 + 1
        thick = max(3, int(0.12 * ppm))
        cx, cy = d.x * ppm, d.y * ppm
        a, b = ((cx - half, cy), (cx + half, cy)) if d.wall == "h" else ((cx, cy - half), (cx, cy + half))
        cv2.line(seal, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), 1, thick)
    free = ((walls == 0) & (seal == 0)).astype(np.uint8)
    _, labels = cv2.connectedComponents(free, connectivity=4)
    outside = int(labels[0, 0])

    reach = 0.45 * ppm
    for d in doors:
        cx, cy = d.x * ppm, d.y * ppm
        dx, dy = (0, 1) if d.wall == "h" else (1, 0)
        d.sides = (int(labels[int(cy - dy * reach), int(cx - dx * reach)]),
                   int(labels[int(cy + dy * reach), int(cx + dx * reach)]))

    yellow = (np.linalg.norm(rgb.astype(np.float32) - YELLOW, axis=2) < 40).astype(np.uint8)
    moments = cv2.moments(yellow, binaryImage=True)
    if moments["m00"] == 0:
        raise ValueError("no highlighted room found")
    sx, sy = moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]
    start_region = int(labels[int(sy), int(sx)])

    found = read_exit_letters(rgb, doors, ppm, outside)
    return Reading(ppm=ppm, doors=doors, start_region=start_region, start_at=(sx / ppm, sy / ppm),
                   outside=outside, letters_found=found)
