import random
from dataclasses import dataclass
from itertools import combinations

import networkx as nx

from .spec import OUTSIDE, Door, FloorPlanSpec, Room, RoomKind

EPS = 1e-6


@dataclass
class PlanConfig:
    seed: int = 0
    width: float = 24.0
    depth: float = 16.0
    corridor_width: float = 2.2
    room_width: tuple[float, float] = (3.2, 6.0)
    back_room_prob: float = 0.4
    loop_prob: float = 0.25
    exits: int = 2
    door_widths: tuple[float, ...] = (0.7, 0.8, 0.9, 1.0, 1.2)
    exit_widths: tuple[float, ...] = (0.9, 1.0, 1.2, 1.5)
    min_shared_wall: float = 1.6


def split_span(total, lo, hi, rng):
    count = max(1, round(total / rng.uniform(lo, hi)))
    weights = [rng.uniform(0.8, 1.25) for _ in range(count)]
    scale = total / sum(weights)
    return [w * scale for w in weights]


def pick_front_depth(band, last, rng):
    if last is not None and rng.random() < 0.5:
        return last
    for _ in range(25):
        depth = band * rng.uniform(0.4, 0.62)
        if last is None or abs(depth - last) >= 1.0:
            return depth
    return last if last is not None else band * 0.5


def lay_out_rooms(cfg, rng):
    band = (cfg.depth - cfg.corridor_width) / 2
    rooms = [
        Room(id="corridor", label="Corridor", kind=RoomKind.corridor,
             x=0.0, y=band, w=cfg.width, h=cfg.corridor_width)
    ]
    count = 0
    for top_band in (True, False):
        y0 = 0.0 if top_band else band + cfg.corridor_width
        x = 0.0
        last_front = None
        for w in split_span(cfg.width, *cfg.room_width, rng):
            slices = [(y0, band)]
            splits = band >= 6.0 and rng.random() < cfg.back_room_prob
            if not splits:
                last_front = None
            if splits:
                front_h = pick_front_depth(band, last_front, rng)
                last_front = front_h
                back_h = band - front_h
                if top_band:
                    slices = [(y0 + back_h, front_h), (y0, back_h)]
                else:
                    slices = [(y0, front_h), (y0 + front_h, back_h)]
            for y, h in slices:
                count += 1
                rooms.append(Room(id=f"r{count}", label=f"Room {count}", x=x, y=y, w=w, h=h))
            x += w
    return rooms


def shared_wall(a, b, min_len):
    left_of = abs(a.x + a.w - b.x) < EPS
    right_of = abs(b.x + b.w - a.x) < EPS
    if left_of or right_of:
        lo, hi = max(a.y, b.y), min(a.y + a.h, b.y + b.h)
        if hi - lo >= min_len:
            return "v", (a.x + a.w if left_of else a.x), lo, hi
    above = abs(a.y + a.h - b.y) < EPS
    below = abs(b.y + b.h - a.y) < EPS
    if above or below:
        lo, hi = max(a.x, b.x), min(a.x + a.w, b.x + b.w)
        if hi - lo >= min_len:
            return "h", (a.y + a.h if above else a.y), lo, hi
    return None


def pick_connections(adjacency, cfg, rng):
    edges = list(adjacency.edges)
    rng.shuffle(edges)
    edges.sort(key=lambda e: "corridor" not in e)
    tree = nx.Graph()
    tree.add_nodes_from(adjacency)
    chosen = []
    for a, b in edges:
        if not nx.has_path(tree, a, b):
            tree.add_edge(a, b)
            chosen.append((a, b))
        elif rng.random() < cfg.loop_prob:
            chosen.append((a, b))
    if not nx.is_connected(tree):
        raise ValueError(f"seed {cfg.seed} produced a plan that falls apart")
    return chosen


def make_door(door_id, a, b, wall, fixed, lo, hi, widths, rng):
    fits = [w for w in widths if w + 0.6 <= hi - lo] or [min(widths)]
    width = rng.choice(fits)
    margin = width / 2 + 0.3
    spot = rng.uniform(lo + margin, hi - margin) if hi - lo > 2 * margin else (lo + hi) / 2
    x, y = (fixed, spot) if wall == "v" else (spot, fixed)
    return Door(id=door_id, a=a, b=b, x=x, y=y, wall=wall, width=width)


def exit_spots(cfg, rooms, rng):
    corridor = rooms[0]
    mid = corridor.y + corridor.h / 2
    ends = [("corridor", "v", 0.0, mid), ("corridor", "v", cfg.width, mid)]
    rng.shuffle(ends)
    perimeter = []
    for r in rooms[1:]:
        if r.y < EPS:
            perimeter.append((r.id, "h", rng.uniform(r.x + 0.9, r.x + r.w - 0.9), 0.0))
        elif r.y + r.h > cfg.depth - EPS:
            perimeter.append((r.id, "h", rng.uniform(r.x + 0.9, r.x + r.w - 0.9), cfg.depth))
    picks = ends[: min(cfg.exits, 2)]
    extra = cfg.exits - len(picks)
    if extra > 0:
        picks += rng.sample(perimeter, min(extra, len(perimeter)))
    return picks


def build_plan(cfg: PlanConfig) -> FloorPlanSpec:
    rng = random.Random(cfg.seed)
    rooms = lay_out_rooms(cfg, rng)
    by_id = {r.id: r for r in rooms}

    adjacency = nx.Graph()
    for a, b in combinations(rooms, 2):
        found = shared_wall(a, b, cfg.min_shared_wall)
        if found:
            adjacency.add_edge(a.id, b.id, wall=found)

    doors = []
    for a, b in pick_connections(adjacency, cfg, rng):
        wall, fixed, lo, hi = adjacency.edges[a, b]["wall"]
        doors.append(make_door(f"d{len(doors) + 1}", a, b, wall, fixed, lo, hi, cfg.door_widths, rng))

    for i, (room_id, wall, x, y) in enumerate(exit_spots(cfg, rooms, rng)):
        width = rng.choice(cfg.exit_widths)
        door = Door(id=f"d{len(doors) + 1}", a=room_id, b=OUTSIDE, x=x, y=y,
                    wall=wall, width=width, label=f"Exit {chr(65 + i)}")
        doors.append(door)

    start = rng.choice([r.id for r in rooms if r.kind == RoomKind.room])
    return FloorPlanSpec(seed=cfg.seed, width=cfg.width, height=cfg.depth,
                         rooms=rooms, doors=doors, start_room=start)
