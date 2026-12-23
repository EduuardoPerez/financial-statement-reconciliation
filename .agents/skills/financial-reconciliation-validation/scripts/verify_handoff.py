"""Check local continuity without writing to Sheets."""

from generate_handoff import verify_generated
from inspect_state import PRIVATE, inspect

if __name__ == "__main__":
    state, data = inspect()
    for name in ("SESSION_HANDOFF", "GITHUB_TRACKING", "PENDING_WORK"):
        if state["card"] not in (PRIVATE / (name + ".md")).read_text():
            raise ValueError("Missing current card in " + name)
    if verify_generated(PRIVATE):
        print("Generated handoff evidence consistent.")
    print("Local evidence consistent. Verify live destination before writing.")
