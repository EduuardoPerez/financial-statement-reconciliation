---
name: financial-reconciliation-validation
description: Resume financial statement reconciliation, investigate discrepancies, verify controlled Sheets imports and prepare the next session.
---

# Reconciliation validation

From the parent repository read SESSION_HANDOFF.md in the ignored
.local-notes/financial-reconciliation directory. Run scripts/verify_handoff.py
from this skill with Python. If missing or stale, reconstruct from private
evidence before editing. Use scripts/inspect_state.py for compact counts and
scripts/compare_totals.py for local ARS discrepancies.

1. [Select work](references/workflow.md)
2. [Verify source files and Gmail receipts](references/evidence.md)
3. [Review exceptions](references/reconciliation.md)
4. [Verify Sheets](references/sheets-validation.md)
5. [Prepare handoff](references/session-handoff.md)

Keep financial details private. Never infer production permission from a test.
Before asking about an unclear purchase, follow the Gmail receipt check in
[evidence.md](references/evidence.md) whenever authorized access is available.
Ask only about remaining exceptions, one at a time.
