import math
from dataclasses import dataclass
from itertools import combinations, islice

import networkx as nx

from .spec import DoorState, FloorPlanSpec


@dataclass
class Escape:
    exit_door: str
    length: float
    rooms: list[str]
    doors: list[str]


def exit_node(door_id):
    return f"exit:{door_id}"


def is_exit_node(node):
    return str(node).startswith("exit:")


def usable(door, min_width, blocked):
    return door.state == DoorState.open and door.id not in blocked and door.width >= min_width


def room_graph(spec: FloorPlanSpec, min_width=0.0, blocked=()):
    g = nx.Graph()
    g.add_nodes_from(r.id for r in spec.rooms)
    for d in spec.doors:
        if usable(d, min_width, blocked):
            far_end = exit_node(d.id) if d.is_exit else d.b
            g.add_edge(d.a, far_end, door=d.id)
    return g


def route_graph(spec: FloorPlanSpec, start, min_width=0.0, blocked=()):
    g = nx.DiGraph()
    g.add_node("start")
    by_room = {}
    for d in spec.doors:
        if not usable(d, min_width, blocked):
            continue
        node = exit_node(d.id) if d.is_exit else d.id
        by_room.setdefault(d.a, []).append((node, (d.x, d.y), d.is_exit))
        if not d.is_exit:
            by_room.setdefault(d.b, []).append((node, (d.x, d.y), False))

    for room_id, members in by_room.items():
        if room_id == start:
            origin = spec.room(room_id).center
            for node, spot, _ in members:
                g.add_edge("start", node, length=math.dist(origin, spot), room=room_id)
        for (n1, p1, exit1), (n2, p2, exit2) in combinations(members, 2):
            run = math.dist(p1, p2)
            if not exit1:
                g.add_edge(n1, n2, length=run, room=room_id)
            if not exit2:
                g.add_edge(n2, n1, length=run, room=room_id)
    return g


def can_escape(spec, start=None, min_width=0.0, blocked=()):
    start = start or spec.start_room
    g = room_graph(spec, min_width, blocked)
    return any(is_exit_node(n) for n in nx.node_connected_component(g, start))


def all_escapes(spec, start=None, min_width=0.0, blocked=()):
    start = start or spec.start_room
    g = route_graph(spec, start, min_width, blocked)
    lengths, paths = nx.single_source_dijkstra(g, "start", weight="length")
    found = []
    for node, length in lengths.items():
        if not is_exit_node(node):
            continue
        path = paths[node]
        edges = list(zip(path, path[1:]))
        found.append(
            Escape(
                exit_door=node.split(":", 1)[1],
                length=length,
                rooms=[g.edges[u, v]["room"] for u, v in edges],
                doors=[v.split(":", 1)[-1] for _, v in edges],
            )
        )
    return sorted(found, key=lambda e: e.length)


def best_escape(spec, start=None, min_width=0.0, blocked=()):
    found = all_escapes(spec, start, min_width, blocked)
    return found[0] if found else None


def is_near_tie(spec, start=None, tolerance=1.0, min_width=0.0, blocked=()):
    found = all_escapes(spec, start, min_width, blocked)
    return len(found) > 1 and found[1].length - found[0].length < tolerance


def route_margin(spec, start=None, min_width=0.0, blocked=()):
    start = start or spec.start_room
    g = route_graph(spec, start, min_width, blocked)
    for node in [n for n in g if is_exit_node(n)]:
        g.add_edge(node, "sink", length=0.0)
    if "sink" not in g:
        return None
    try:
        routes = list(islice(nx.shortest_simple_paths(g, "start", "sink", weight="length"), 2))
    except nx.NetworkXNoPath:
        return None
    if len(routes) < 2:
        return math.inf
    first, second = (sum(g.edges[u, v]["length"] for u, v in zip(r, r[1:])) for r in routes)
    return second - first
