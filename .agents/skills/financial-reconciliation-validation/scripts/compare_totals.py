"""Compare private signed ARS subtotals by explicit closing date."""

from decimal import Decimal, localcontext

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
        source_amounts = [Decimal(p["amount"]) for p in charges]
        cells = [r["cells"] for r in data["snapshot"]["rows"]]
        recorded_amounts = [
            Decimal(str(c["D"]["effective"]))
            for c in cells
            if c["E"]["effective"] == state["instrument"]
            and c["G"]["effective"] == period
            and c["C"]["effective"] == "ARS"
        ]
        amounts = source_amounts + recorded_amounts
        if any(not value.is_finite() for value in amounts):
            raise ValueError("Nonfinite period amount")
        scale = min(value.as_tuple().exponent for value in amounts)
        digits = max(value.adjusted() for value in amounts)
        with localcontext() as context:
            context.prec = max(1, digits - scale + len(str(len(amounts))) + 2)
            total = sum(source_amounts, Decimal(0))
            recorded = -sum(recorded_amounts, Decimal(0))
            difference = total - recorded
        yield period, total, recorded, difference


if __name__ == "__main__":
    print("Cycle | Statement | Recorded | Difference (ARS)")
    for row in compare(*inspect()):
        print(*row, sep=" | ")
