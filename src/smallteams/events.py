"""Immutable trace entries shared by the scheduler and scenario choreography."""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


type EventValue = str | int | bool


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    component: str
    explanation: str
    shop_id: str | None = None
    order_id: str | None = None
    date: str | None = None
    job_id: str | None = None
    details: Mapping[str, EventValue] = field(default_factory=lambda: MappingProxyType({}))
    sequence: int = 0
    tick: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))
