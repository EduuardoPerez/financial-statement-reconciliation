"""Read private evidence from the current workspace."""

import hashlib
import json
from pathlib import Path

PRIVATE = Path.cwd() / ".local-notes/financial-reconciliation"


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
    rows = {r["row"] for r in data["snapshot"]["rows"]}
    if rows.intersection(data["free"]) or any(
        r["row"] not in rows for r in data["relations"]
    ):
        raise ValueError("Conflicting rows")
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
