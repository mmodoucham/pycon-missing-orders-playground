"""Modeled execution, release and ownership boundaries for the same import."""

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal

from .fixtures import SHOP_A, SHOP_B


@dataclass(frozen=True, slots=True)
class Topology:
    execution: Literal["inline", "queued"]
    processes: int
    releases: int
    component: str
    ownership: str
    explanation: str


TOPOLOGIES = MappingProxyType({
    "monolith": Topology(
        "inline", 1, 1, "application", "report application",
        "The report application imports and serves the report in one process and release.",
    ),
    "modular": Topology(
        "inline", 1, 1, "import module", "report application",
        "An import module changes code organization. Execution stays inline in the same process and release.",
    ),
    "worker": Topology(
        "queued", 2, 1, "background worker", "report application",
        "A background worker leases import jobs in a separate process shipped in the same release.",
    ),
    "service": Topology(
        "queued", 2, 2, "ingestion service", "ingestion service",
        "A separately released ingestion service owns imports and exposes a report read contract.",
    ),
})


@dataclass(frozen=True, slots=True)
class ShopRoutes:
    """Each shop has one authoritative import route."""

    shop_a: str = "monolith"
    shop_b: str = "monolith"

    def route_for(self, shop_id: str) -> str:
        match shop_id:
            case "shop-a":
                return self.shop_a
            case "shop-b":
                return self.shop_b
            case _:
                raise ValueError(f"No route configured for {shop_id}")

    def change(self, shop_id: str, route: str, *, in_flight: bool) -> "ShopRoutes":
        if in_flight:
            raise ValueError(f"Wait for imports for {shop_id} to settle before changing its route")
        if route not in TOPOLOGIES:
            raise ValueError(f"Invalid topology {route}")
        if shop_id == SHOP_A:
            return replace(self, shop_a=route)
        if shop_id == SHOP_B:
            return replace(self, shop_b=route)
        raise ValueError(f"No route configured for {shop_id}")
