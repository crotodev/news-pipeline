# Operating the analytics console

Start with **Overview**. Check the deployment banner, observation time and coverage window before interpreting counts. Select the same time basis throughout an investigation. Publication time can be missing. Receipt time answers when analytics received a record. Scrape time describes the crawler's observation.

| Goal | Workflow | Evidence to keep |
| --- | --- | --- |
| Investigate a degraded stage | Open Operations from Overview, inspect the stage, then follow its run or batch to the article or error where correlation exists. | Record topic, partition, offset, checkpoint generation and observation time. An unknown link means that evidence is missing. |
| Find a specific story | In Articles, enter the search text, source and time range. Inspect the body, revisions, inference and lineage. Save the filters and columns for future sessions. | Use the revision ID for content identity. A URL may have multiple revisions. Restart paging when the console reports a changed snapshot. |
| Inspect a chart cohort | Pick a mark or its keyboard-accessible data-table action. Follow the resolved time bounds and filters into Articles and start an export. | Inspect the completed job and manifest for filter context, row count and checksum. Download using the owning account. |
| Share a dashboard | Edit the layout, filters and panels, publish a revision and set the intended visibility. A collaborator can open the shared publication or clone it to edit a separate copy. | Record dashboard and published revision IDs. Publishing a new revision preserves the earlier publication. |
| Evaluate predictions | Review a displayed prediction with its revision and model context. Select the matching version and reviewed sample in Models. | Report the labeled sample size and selection window with the score. Drift compares distributions across windows and cannot establish accuracy. |
| Respond to an incident | Inspect the trigger window and rule, acknowledge the episode, then look for recovery observations and resolution history. | Acknowledgement records an operator action. The observed condition clears when the recovery rule is satisfied. |
| Run bounded work | For replay, inspect the frozen preview and then confirm. For a configured crawler, choose a registered spider, request/runtime limits and schedule. Follow the job activity through its terminal outcome. | For replay, distinguish physical sends from logical identity. For crawls, check worker progress, cancellation and any partial deliveries. |
| Reconcile imported history | Import an approved catalog entry. Compare counts, byte identity, coverage and retained receipt provenance before and after repeating the import. | The same archive rows retain their identifiers. Legacy sources may have unknown transport or model identity. |

Local accounts authenticate through the configured console origin. Shared deployments use the configured HTTPS identity provider. Reauthenticate after session expiry and use the displayed role to determine available controls. Optional providers and monitoring can be unavailable while previously stored articles remain readable. Use the feature's own observation and timestamp to check readiness.

Operational references cover [authentication](authentication.md), [managed crawls](managed-crawls.md), [exports and reports](exports-and-reports.md), [history and retention](history-and-retention.md), the [recovery runbook](runbook.md) and [release measurements](release-validation.md).
