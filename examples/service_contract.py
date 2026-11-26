"""Model a report reading a versioned service response through JSON."""

import json
from typing import TypedDict

from examples.modular import import_orders, report
from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES


class ReportResponse(TypedDict):
    schema_version: int
    total: int
    order_count: int


def encode_report(incoming: tuple[Order, ...]) -> str:
    summary = report(import_orders(incoming))
    return json.dumps({"schema_version": 1, **summary})


def decode_report(payload: str) -> ReportResponse:
    response: object = json.loads(payload)
    if not isinstance(response, dict):
        raise ValueError("Report response must be a JSON object")

    schema_version = response.get("schema_version")
    total = response.get("total")
    count = response.get("order_count")
    if type(schema_version) is not int or schema_version != 1:
        raise ValueError("Unsupported report schema")
    if type(total) is not int or total < 0 or type(count) is not int or count < 0:
        raise ValueError("Report requires nonnegative integer total and order count")
    return {"schema_version": schema_version, "total": total, "order_count": count}


if __name__ == "__main__":
    print(json.dumps(decode_report(encode_report(FIXTURES["retry"]))))
