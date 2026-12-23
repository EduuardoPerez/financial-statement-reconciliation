"""Read private evidence from the current workspace."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

PRIVATE = Path.cwd() / ".local-notes/financial-reconciliation"


def validate_snapshot(snapshot, relations, free):
    rows = snapshot["rows"]
    if any(type(r["row"]) is not int or r["row"] < 3 for r in rows) or any(
        type(number) is not int or number < 3 for number in free
    ):
        raise ValueError("Invalid physical row inventory")
    if any(
        not isinstance(r["import_key"], str)
        or not r["import_key"]
        or type(r["row"]) is not int
        for r in relations
    ):
        raise ValueError("Invalid allocation identity")
    by_row = {r["row"]: r for r in rows}
    if (
        len(by_row) != len(rows)
        or len(set(free)) != len(free)
        or set(by_row).intersection(free)
    ):
        raise ValueError("Conflicting row inventory")
    pairs = [(r["import_key"], r["row"]) for r in relations]
    if len(set(pairs)) != len(pairs) or any(row not in by_row for _, row in pairs):
        raise ValueError("Conflicting allocation inventory")
    for row in rows:
        amount = row["cells"]["D"]["effective"]
        if not Decimal(str(amount)).is_finite():
            raise ValueError("Invalid snapshot amount")
    if any(not Decimal(str(r["allocation"])).is_finite() for r in relations):
        raise ValueError("Invalid allocation amount")
    return by_row


def inspect(root=PRIVATE):
    state = json.loads((root / "state.json").read_text())
    data = {}
    for key in ("snapshot", "relations", "free", "movements"):
        info = state["files"][key]
        path = (root / info["path"]).resolve()
        if root.resolve() not in path.parents:
            raise ValueError("External path")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != info["sha256"]:
            raise ValueError("Stale " + key)
        data[key] = (
            [json.loads(r) for r in raw.splitlines()]
            if key == "movements"
            else json.loads(raw)
        )
    validate_snapshot(data["snapshot"], data["relations"], data["free"])
    return state, data


if __name__ == "__main__":
    state, data = inspect()
    print(
        state["card"],
        len(data["snapshot"]["rows"]),
        "rows",
        len(data["relations"]),
        "allocations",
        len(data["movements"]),
        "observations",
    )
