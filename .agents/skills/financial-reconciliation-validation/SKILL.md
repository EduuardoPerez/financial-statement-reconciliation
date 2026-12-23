---
name: financial-reconciliation-validation
description: Resume financial statement reconciliation, investigate discrepancies, verify controlled Sheets imports and prepare the next session.
---

# Reconciliation validation

From the parent repository run scripts/verify_handoff.py with Python. Read the
current generated handoff under `.local-notes/financial-reconciliation/handoff-generated/`
using its `current.json` pointer. When missing or stale, use scripts/generate_handoff.py
with the verified local state and history. Consult SESSION_HANDOFF.md as the private
historical/fallback entry point. Use scripts/inspect_state.py and scripts/compare_totals.py
for compatible compact counts and local ARS discrepancies. Verify the live Project
before selecting a card and read the authorized destination before writing.

1. [Select work](references/workflow.md)
2. [Verify source files and Gmail receipts](references/evidence.md)
3. [Review exceptions](references/reconciliation.md)
4. [Verify Sheets](references/sheets-validation.md)
5. [Prepare handoff](references/session-handoff.md)

Keep financial details private. Never infer production permission from a test.
Before asking about an unclear purchase, follow the Gmail receipt check in
[evidence.md](references/evidence.md) whenever authorized access is available.
Ask only about remaining exceptions, one at a time.
