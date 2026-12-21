"""Compare private signed ARS subtotals by explicit closing date."""

from decimal import Decimal
from inspect_state import inspect


def compare(state, data):
    for period, close in state["cycles"].items():
        charges = [
            x["parsed"]
            for x in data["movements"]
            if x["source"]["system"] == state["system"]
            and x["references"].get("statement_close") == close
            and x["parsed"]["currency"] == "ARS"
            and not x["parsed"]["description"].startswith("SU PAGO")
        ]
        if not charges:
            raise ValueError("Missing statement " + period)
        total = sum(Decimal(p["amount"]) for p in charges)
        cells = [r["cells"] for r in data["snapshot"]["rows"]]
        recorded = -sum(
            Decimal(str(c["D"]["effective"]))
            for c in cells
            if c["E"]["effective"] == state["instrument"]
            and c["G"]["effective"] == period
            and c["C"]["effective"] == "ARS"
        )
        yield period, total, recorded, total - recorded


if __name__ == "__main__":
    print("Cycle | Statement | Recorded | Difference (ARS)")
    for row in compare(*inspect()):
        print(*row, sep=" | ")
