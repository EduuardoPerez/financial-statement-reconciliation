# Financial statement reconciliation

This workspace brings together the independent repositories that turn bank statements into reviewed import rows for Google Sheets. The parent owns development setup and cross-repository coordination.

| Component | Responsibility and maintained contracts |
| --- | --- |
| [Processor](https://github.com/EduuardoPerez/financial-statement-processor) | Extracts statement movements. Its [package contract](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_DATA_CONTRACT_V1.md), [rules](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_RULES_V1.md) and [review contract](https://github.com/EduuardoPerez/financial-statement-processor/blob/main/docs/RECONCILIATION_REVIEW_V1.md) describe the inputs available to consumers. |
| [Sheets synchronizer](https://github.com/EduuardoPerez/financial-statement-sheets-sync) | Reconciles observations and prepares reviewed rows. It documents the [reconciliation result](https://github.com/EduuardoPerez/financial-statement-sheets-sync/blob/main/docs/RECONCILIATION_RESULT_V1.md) and [historical preview](https://github.com/EduuardoPerez/financial-statement-sheets-sync/blob/main/docs/HISTORICAL_PREVIEW_V1.md). |
| [Planned orchestrator](https://github.com/EduuardoPerez/financial-statement-sheets-sync/issues/5) | Will coordinate execution and resumption after the synchronizer's command and result interface is defined. |

Track shared work in the [reconciliation Project](https://github.com/users/EduuardoPerez/projects/1). Keep private evidence under the ignored `.local-notes/` directory.
