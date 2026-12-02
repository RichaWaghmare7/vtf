from .oracle import all_escapes
from .spec import DoorState
from .tasks import Task


def classify_error(task: Task, parsed):
    if parsed is None:
        return "unparseable answer"
    if parsed == "unknown":
        return "abstained"
    if task.qtype == "reach":
        return "ignored a blocked or locked door" if parsed == "yes" else "missed an open route"
    if task.qtype == "accessible":
        return "ignored a narrow door" if parsed == "yes" else "called a usable route unusable"
    if task.qtype == "nearest":
        return nearest_mistake(task, parsed)
    return count_mistake(task, parsed)


def nearest_mistake(task, parsed):
    exits = {d.label: d for d in task.spec.doors if d.is_exit}
    chosen = exits.get(parsed)
    if chosen is None:
        return "named an exit that does not exist"
    if chosen.state != DoorState.open:
        return "chose a blocked or locked exit"
    reachable = {e.exit_door for e in all_escapes(task.spec)}
    if chosen.id not in reachable:
        return "chose an exit it cannot reach"
    return "chose a farther exit"


def count_mistake(task, parsed):
    try:
        gap = int(parsed) - int(task.answer)
    except ValueError:
        return "unparseable answer"
    kind = "overcounted doors" if gap > 0 else "undercounted doors"
    return f"{kind} (off by one)" if abs(gap) == 1 else kind
