"""Move import authority for one synthetic shop and model a safe rollback."""

import json
from typing import Literal

from examples.monolith import import_and_report
from examples.service_contract import decode_report, encode_report
from smallteams.fixtures import FIXTURES, SHOP_A, SHOP_B


Route = Literal["monolith", "service"]


def route_for(shop_id: str, migrated_shop: str | None) -> Route:
    return "service" if shop_id == migrated_shop else "monolith"


def rollback(migrated_shop: str, unsettled_shops: tuple[str, ...]) -> str | None:
    if migrated_shop in unsettled_shops:
        return migrated_shop
    return None


def main() -> None:
    migrating = SHOP_A
    return_to_monolith = rollback(migrating, unsettled_shops=(SHOP_B,))
    staged_orders = FIXTURES["retry"]
    original = import_and_report(staged_orders)
    migrated = decode_report(encode_report(staged_orders))
    report_matches = all(original[key] == migrated[key] for key in ("total", "order_count"))
    print(json.dumps({
        "migrated_a": route_for(SHOP_A, migrating),
        "unmigrated_b": route_for(SHOP_B, migrating),
        "rollback_a": route_for(SHOP_A, return_to_monolith),
        "source_matches_destination": report_matches,
        "busy_rollback_blocked": rollback(migrating, unsettled_shops=(SHOP_A,)) == migrating,
    }))


if __name__ == "__main__":
    main()
