from typing import Literal

from pydantic import BaseModel

from .spec import FloorPlanSpec


class Task(BaseModel):
    id: str
    pair_id: str
    role: Literal["base", "twin"]
    qtype: str
    question: str
    answer: str
    answer_type: Literal["yes_no", "exit", "count"]
    spec: FloorPlanSpec
    edit: dict = {}
    render_hints: dict = {}
    meta: dict = {}
