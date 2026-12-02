import random

import networkx as nx

from .generate import PlanConfig, build_plan
from .oracle import all_escapes, best_escape, can_escape, is_exit_node, is_near_tie, room_graph, route_margin
from .spec import DoorState, RoomKind
from .tasks import Task

ACCESS_MIN = 0.9
TIE_MARGIN = 1.0
QTYPES = ("reach", "nearest", "count", "accessible")

HAZARD_NOTE = "Doors drawn as blocked or locked cannot be passed."
ASKS = {
    "reach": "Can the person in the highlighted room reach an exit?",
    "nearest": "Which exit is closest to the person in the highlighted room by walking distance? Answer with the exit label.",
    "count": "How many doors does the person in the highlighted room pass through on the shortest route to an exit, counting the exit door? Answer with a number.",
    "accessible": (
        f"Wheelchair users need every door on their route to be at least {ACCESS_MIN} m wide, and door widths are "
        "labelled on the plan. Can the person in the highlighted room reach an exit by such a route?"
    ),
}
ANSWER_TYPES = {"reach": "yes_no", "accessible": "yes_no", "nearest": "exit", "count": "count"}


def solve(spec, qtype):
    if qtype == "reach":
        return "yes" if can_escape(spec) else "no"
    if qtype == "accessible":
        return "yes" if can_escape(spec, min_width=ACCESS_MIN) else "no"
    escape = best_escape(spec)
    if escape is None:
        return None
    if qtype == "nearest":
        return spec.door(escape.exit_door).label
    return str(len(escape.doors))


def is_clear(spec, qtype):
    if qtype == "nearest":
        return not is_near_tie(spec, tolerance=TIE_MARGIN)
    if qtype == "count":
        margin = route_margin(spec)
        return margin is not None and margin >= TIE_MARGIN
    return True


def with_blocked(spec, door_ids):
    twin = spec.model_copy(deep=True)
    for door_id in door_ids:
        twin.door(door_id).state = DoorState.blocked
    return twin


def with_opened(spec, door_ids):
    twin = spec.model_copy(deep=True)
    for door_id in door_ids:
        twin.door(door_id).state = DoorState.open
    return twin


def with_narrowed(spec, door_ids, width):
    twin = spec.model_copy(deep=True)
    for door_id in door_ids:
        twin.door(door_id).width = width
    return twin


def scatter_hazards(spec, count, rng):
    doors = [d for d in spec.doors if d.state == DoorState.open]
    rng.shuffle(doors)
    placed = 0
    for door in doors:
        if placed == count:
            break
        door.state = rng.choice([DoorState.locked, DoorState.blocked])
        if can_escape(spec):
            placed += 1
        else:
            door.state = DoorState.open


def find_cut(spec, rng, min_width=0.0, max_size=3, guard=("start",)):
    g = room_graph(spec, min_width)
    exits = [n for n in g if is_exit_node(n)]
    if not exits:
        return None
    for node in exits:
        g.add_edge(node, "sink", capacity=1000)
    for u, v, data in g.edges(data=True):
        if "door" not in data:
            continue
        near_start = spec.start_room in (u, v)
        near_exit = is_exit_node(u) or is_exit_node(v)
        guarded = ("start" in guard and near_start) or ("exits" in guard and near_exit)
        data["capacity"] = 1000 if guarded else 1 + rng.random() * 0.01
    value, (near_side, _) = nx.minimum_cut(g, spec.start_room, "sink")
    if value > max_size + 0.5:
        return None
    return [
        data["door"]
        for u, v, data in g.edges(data=True)
        if "door" in data and (u in near_side) != (v in near_side)
    ]


def describe_edit(base, twin):
    if base.rooms != twin.rooms or base.start_room != twin.start_room or len(base.doors) != len(twin.doors):
        raise ValueError("twin changed more than door state or width")
    states, widths = {}, {}
    for a, b in zip(base.doors, twin.doors):
        if a.model_dump(exclude={"state", "width"}) != b.model_dump(exclude={"state", "width"}):
            raise ValueError(f"door {a.id} moved or changed identity")
        if a.state != b.state:
            states[a.id] = [a.state.value, b.state.value]
        if a.width != b.width:
            widths[a.id] = [a.width, b.width]
    return {"state_changes": states, "width_changes": widths}


def pick_cut(base, rng, min_width, options):
    order = list(options)
    rng.shuffle(order)
    for guard in order:
        cut = find_cut(base, rng, min_width=min_width, guard=guard)
        if cut:
            return cut
    return None


CUT_STYLES = {"exits": ("start",), "trap": ("exits",), "wing": ("exits", "start")}


def back_rooms(spec):
    near_corridor = set()
    for d in spec.doors:
        if "corridor" in (d.a, d.b) and not d.is_exit:
            near_corridor.add(d.b if d.a == "corridor" else d.a)
    return [r.id for r in spec.rooms if r.kind == RoomKind.room and r.id not in near_corridor]


def build_twin(base, qtype, rng, style="trap"):
    if qtype == "reach":
        cut = find_cut(base, rng, guard=CUT_STYLES[style])
        return with_blocked(base, cut) if cut else None
    if qtype == "accessible":
        cut = pick_cut(base, rng, ACCESS_MIN, [("start",), ("exits",)])
        return with_narrowed(base, cut, rng.choice([0.7, 0.8])) if cut else None
    before = solve(base, qtype)
    candidates = [with_blocked(base, [d]) for d in best_escape(base).doors]
    if qtype == "count":
        shut = [d.id for d in base.doors if d.state != DoorState.open and not d.is_exit]
        candidates += [with_opened(base, [d]) for d in shut]
    options = []
    for candidate in candidates:
        after = solve(candidate, qtype)
        if after is not None and after != before and is_clear(candidate, qtype):
            options.append(candidate)
    return rng.choice(options) if options else None


def add_decoys(base, twin, qtype, rng):
    edit = describe_edit(base, twin)
    critical = set(edit["state_changes"]) | set(edit["width_changes"])
    pool = [d for d in base.doors if d.id not in critical and d.state == DoorState.open
            and ((qtype == "reach" and not d.is_exit) or (qtype == "accessible" and d.width >= ACCESS_MIN))]
    rng.shuffle(pool)
    current, picked = base, 0
    for door in pool:
        if qtype == "reach":
            trial = with_blocked(current, [door.id])
            still_fine = can_escape(trial)
        else:
            trial = with_narrowed(current, [door.id], rng.choice([0.7, 0.8]))
            still_fine = can_escape(trial, min_width=ACCESS_MIN)
        if still_fine:
            current, picked = trial, picked + 1
        if picked == len(critical):
            return current
    return None


def plan_config(seed, difficulty, rng):
    return PlanConfig(
        seed=seed,
        width=round(18 + 14 * difficulty + rng.uniform(-1, 1), 1),
        back_room_prob=0.1 + 0.4 * difficulty,
        loop_prob=0.2 + 0.4 * difficulty,
        exits=2 if difficulty < 0.5 else 3,
    )


def make_pair(qtype, seed, difficulty):
    rng = random.Random(f"{qtype}-{seed}")
    base = build_plan(plan_config(seed, difficulty, rng))
    hazards = round(2 * difficulty) + (2 if qtype == "count" else 0)
    style = rng.choices(["exits", "trap", "wing"], weights=[1, 1, 3])[0]
    if qtype == "reach" and style == "wing":
        wings = back_rooms(base)
        if wings:
            base.start_room = rng.choice(wings)
        else:
            style = "trap"
    scatter_hazards(base, hazards, rng)

    answer = solve(base, qtype)
    if answer is None or not is_clear(base, qtype):
        return None
    if qtype in ("reach", "accessible") and answer != "yes":
        return None
    if qtype == "nearest" and len(all_escapes(base)) < 2:
        return None

    twin = build_twin(base, qtype, rng, style)
    if twin is None:
        return None
    twin_answer = solve(twin, qtype)
    if twin_answer is None or twin_answer == answer or not is_clear(twin, qtype):
        return None

    if qtype in ("reach", "accessible"):
        base = add_decoys(base, twin, qtype, rng)
        if base is None:
            return None
    edit = describe_edit(base, twin)
    pair_id = f"{qtype}-{seed}"
    hints = {"label_door_widths": qtype == "accessible", "scale_bar": True}
    detour = qtype == "accessible" and best_escape(base).doors != best_escape(base, min_width=ACCESS_MIN).doors
    tasks = []
    for role, spec, ans in (("base", base, answer), ("twin", twin, twin_answer)):
        tasks.append(
            Task(
                id=f"{pair_id}-{role}",
                pair_id=pair_id,
                role=role,
                qtype=qtype,
                question=f"{HAZARD_NOTE} {ASKS[qtype]}",
                answer=ans,
                answer_type=ANSWER_TYPES[qtype],
                spec=spec,
                edit=edit if role == "twin" else {},
                render_hints=hints,
                meta={
                    "difficulty": difficulty,
                    "rooms": len(spec.rooms),
                    "doors": len(spec.doors),
                    "hazards": hazards,
                    "detour_needed": detour,
                },
            )
        )
    return tasks
