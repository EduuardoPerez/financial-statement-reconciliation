After each verified batch retain receipts and snapshots. Update state.json relative paths and SHA-256 hashes only after verification. Keep historical DECISIONS.md, BUSINESS_RULES.md, prior notes and source evidence intact. Regenerate current projections from the state and status artifacts instead of hand-editing derived period totals. Run verification from a fresh shell. Publish sanitized findings only.

## Generate and verify private continuity

From the parent repository:

```sh
python3 -B .agents/skills/financial-reconciliation-validation/scripts/generate_handoff.py
python3 -B .agents/skills/financial-reconciliation-validation/scripts/verify_handoff.py
```

The generator uses existing state.json hashes, GITHUB_TRACKING.md order,
PENDING_WORK.md first card, and historical decision/rule references. It verifies
an existing orchestrator history database using `history-status` from the sibling
checkout (`--history-db` relative to the private root; default established archive
`orch07-evidence/history.sqlite`). An archived status is historical evidence. If the
orchestrator is unavailable, supply a previously captured v1 status with
`--history-report PATH --history-sha256 SHA256`; it is marked a digest-checked
captured report. If no history exists, the legacy offline fallback remains explicitly
unavailable. Missing configured evidence, inconsistent history projection,
conflicting board/pending metadata or changed source/hash prevents publication.
Use `--result-checkpoint` for a pinned result and manifest instead of the default
checkpoint adjacent to the package. Historical candidates are investigation leads;
the report never asks an owner question automatically.

The current pointer names one immutable generation containing `summary.json`,
`summary.md`, `period-totals.csv` and `evidence-index.json`. All paths stay within
`.local-notes/financial-reconciliation/`. Generation is deterministic for unchanged
inputs; repeated publication is a no-op. The pointer is replaced only after all
files and hashes validate. A crash before publication preserves the preceding
pointer; rerunning safely publishes the complete generation. Verification checks
all generation files, their cross-consistency and recorded current-input hashes.
It reports stale metadata. Do not edit generated files. Update private board order
and pending work from live GitHub, then regenerate. The state card is historical
context. SESSION_HANDOFF.md remains a historical/fallback entry point.

## Freshness and unfinished assisted operations

The offline projection never authorizes a financial write. If a verified read-only
capture of the authorized copy is available, pass `--live-receipt PATH` using the
private v1 JSON format:

```json
{"schema_version":"1.0","sheet_id":"synthetic-sheet","observed_at":"2025-01-31T12:00:00Z","remote_revision":"opaque-revision","local_state_sha256":"<state.json byte digest>","files":{"snapshot":{"path":"live/snapshot.json","sha256":"<digest>"},"relations":{"path":"live/relations.json","sha256":"<digest>"},"free":{"path":"live/free.json","sha256":"<digest>"}}}
```

The capture must be from the same destination and bind to the state being
compared. Only actual typed rows, controls and free inventory establish the
result at the recorded read. Conflicting destination evidence is rejected; stale
bindings and different remote effects remain investigation cases. The generator
never changes the state pointer or replays an operation. A matching receipt is
evidence at its read time. If the connector is unavailable, run offline and retain
that limitation. Obtain an independent read through the owner's configured
read-only path when authorized, or use manual review with source evidence.
Never fabricate a live receipt or approve a write while freshness is unknown.

The generator compares supported lot control triples or exact pinned preview
allocations against local controls and typed historical rows. Partial, missing
or conflicting controls, changed historical rows, unknown intent and missing
captures remain unresolved. A matching historical capture is local evidence only.
Investigate differing remote results, uncertain program effects, incomplete or
conflicting assisted controls, and remaining pinned reconciliation cases in that
order. Confirm live board and source coverage; inspect prior decisions and source
details, then consult optional Gmail receipts read-only when authorized. Ask the
owner only about the remaining genuine ambiguity, one at a time. Obtain exact
destination/digest/key approval before an authorized write, verify readback and
periodic subtotals, and use the existing recovery contract for uncertain effects.
Preserve evidence and never replay blindly.
