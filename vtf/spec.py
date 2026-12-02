from enum import Enum
from typing import Literal

from pydantic import BaseModel, model_validator

OUTSIDE = "outside"


class DoorState(str, Enum):
    open = "open"
    locked = "locked"
    blocked = "blocked"


class RoomKind(str, Enum):
    room = "room"
    corridor = "corridor"


class Room(BaseModel):
    id: str
    label: str
    kind: RoomKind = RoomKind.room
    x: float
    y: float
    w: float
    h: float

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2, self.y + self.h / 2)


class Door(BaseModel):
    id: str
    a: str
    b: str
    x: float
    y: float
    wall: Literal["h", "v"]
    width: float
    state: DoorState = DoorState.open
    label: str | None = None

    @property
    def is_exit(self) -> bool:
        return self.b == OUTSIDE


class FloorPlanSpec(BaseModel):
    seed: int
    width: float
    height: float
    rooms: list[Room]
    doors: list[Door]
    start_room: str | None = None

    @model_validator(mode="after")
    def doors_point_at_real_rooms(self):
        known = {r.id for r in self.rooms} | {OUTSIDE}
        for d in self.doors:
            if d.a not in known or d.b not in known:
                raise ValueError(f"door {d.id} points at a room that does not exist")
        return self

    def room(self, room_id: str) -> Room:
        return next(r for r in self.rooms if r.id == room_id)

    def door(self, door_id: str) -> Door:
        return next(d for d in self.doors if d.id == door_id)
