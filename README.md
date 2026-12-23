# Financial statement reconciliation

This workspace brings together the independent repositories that turn bank statements into reviewed import rows for Google Sheets. The parent owns development setup and cross-repository coordination.

| Component | Responsibility and maintained contracts |
| --- | --- |
| [Processor](https://github.com/EduuardoPerez/financial-statement-processor) | Extracts statement movements. Its [package contract](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_DATA_CONTRACT_V1.md), [rules](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_RULES_V1.md) and [review contract](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_REVIEW_V1.md) describe the inputs available to consumers. |
| [Sheets synchronizer](https://github.com/EduuardoPerez/financial-statement-sheets-sync) | Reconciles observations and prepares reviewed rows. It documents the [reconciliation result](https://github.com/EduuardoPerez/financial-statement-sheets-sync/blob/main/docs/RECONCILIATION_RESULT_V1.md) and [historical preview](https://github.com/EduuardoPerez/financial-statement-sheets-sync/blob/main/docs/HISTORICAL_PREVIEW_V1.md). |
| [Orchestrator](https://github.com/EduuardoPerez/financial-statement-orchestrator) | Coordinates local runs, checkpoints, and resumption. The synchronizer documents its current [orchestrator boundary](https://github.com/EduuardoPerez/financial-statement-sheets-sync/blob/main/docs/ORCHESTRATOR_BOUNDARY_V1.md). See the [run contract](https://github.com/EduuardoPerez/financial-statement-orchestrator/blob/main/docs/RUN_V1.md) for review and approval boundaries. |
| [Gmail](https://github.com/EduuardoPerez/financial-statement-gmail) | Optional read-only receipt evidence; supports offline synthetic tests without mailbox credentials. |

The [product acceptance matrix v1](docs/ACCEPTANCE_V1.md) defines independent source coverage, reconciliation, persistence, recovery and controlled replay checks across components.

The [local persistence contract v1](docs/PERSISTENCE_V1.md) specifies data ownership, versioned stores, decision provenance, and reversible migration acceptance.

Track shared work in the [reconciliation Project](https://github.com/users/EduuardoPerez/projects/1). Keep private evidence under the ignored `.local-notes/` directory.

## Quick start

Install Git and [uv](https://docs.astral.sh/uv/), then run:

```sh
git clone https://github.com/EduuardoPerez/financial-statement-reconciliation.git
cd financial-statement-reconciliation
./scripts/setup-dev.sh
```

Open `reconciliation.code-workspace` in VS Code. All four components have test and quality tasks and can also be opened independently. Setup reuses existing component branches and commits. If a step fails, resolve the reported error and rerun the command. Development setup requires neither private statements nor Google Sheets credentials.

## Development checks

Python 3.15 is selected by `.python-version` and used by CI. Run the workspace
tests with `python3.15 -m unittest discover -s tests -v`.

Install [pre-commit](https://pre-commit.com/) as a development tool, then run
`pre-commit install` once in this repository. Run all hooks on demand with
`pre-commit run --all-files`. The hooks lint and format the tests with Ruff and
check the setup script's Bash syntax.

## Resume validation

Use the [validation skill](.agents/skills/financial-reconciliation-validation/SKILL.md)
from the parent checkout. The following read-only checks require an existing
private handoff. They never access live sheets.

```sh
python3 .agents/skills/financial-reconciliation-validation/scripts/generate_handoff.py
python3 .agents/skills/financial-reconciliation-validation/scripts/verify_handoff.py
python3 .agents/skills/financial-reconciliation-validation/scripts/inspect_state.py
python3 .agents/skills/financial-reconciliation-validation/scripts/compare_totals.py
```

The generated private handoff is a reproducible, hash-verified current projection under `.local-notes/financial-reconciliation/handoff-generated/`. It consumes recorded board order and validated orchestration status, identifies unresolved assisted effects, and distinguishes offline integrity from live freshness. See the skill's [handoff reference](.agents/skills/financial-reconciliation-validation/references/session-handoff.md).

The private state.json maps each file role (snapshot, relations, free, movements)
to a relative path and sha256. It also records the active card, source system,
instrument and cycle labels mapped to statement closing dates. Compare only
one annual series per snapshot. The ARS comparison assumes positive charges,
negative credits and payment descriptions starting with SU PAGO. Verify
the live destination separately before resuming any import.
