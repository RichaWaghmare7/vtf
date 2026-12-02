import re

from .tasks import Task

NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten".split())}

SUFFIX = (
    "Think it through, then finish with a final line of the form 'Answer: <your answer>'. "
    "If the plan does not show enough to decide, finish with 'Answer: unknown' instead."
)

BRIEF_SUFFIX = (
    "Do not explain. Reply with only one final line of the form 'Answer: <your answer>'. "
    "If the plan does not show enough to decide, reply 'Answer: unknown'."
)

UNKNOWN = re.compile(r"\b(unknown|undetermined|cannot be determined|can't be determined|not enough information|insufficient)\b")


def prompt_for(task: Task, brief: bool = False) -> str:
    return f"{task.question}\n\n{BRIEF_SUFFIX if brief else SUFFIX}"


def final_line(text):
    hits = re.findall(r"answer\s*[:\-]\s*(.+)", text, flags=re.IGNORECASE)
    return hits[-1].strip() if hits else text.strip().splitlines()[-1] if text.strip() else ""


def parse(text, answer_type):
    tail = final_line(text).lower()
    if UNKNOWN.search(tail):
        return "unknown"
    if answer_type == "yes_no":
        found = re.findall(r"\b(yes|no)\b", tail)
        return found[0] if found else None
    if answer_type == "exit":
        match = re.search(r"exit\s*([a-z])\b", tail) or re.fullmatch(r"\W*([a-z])\W*", tail)
        return f"Exit {match.group(1).upper()}" if match else None
    digits = re.search(r"\d+", tail)
    if digits:
        return digits.group(0)
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", tail):
            return str(value)
    return None


def grade(task: Task, response: str) -> bool:
    return parse(response, task.answer_type) == task.answer


def pair_score(base_ok: bool, twin_ok: bool) -> bool:
    return base_ok and twin_ok


def blind_prompt(task: Task, brief: bool = False) -> str:
    return f"{task.question}\n\nNo image is attached to this message.\n\n{BRIEF_SUFFIX if brief else SUFFIX}"
