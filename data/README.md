# Study run registry

[run_registry.csv](run_registry.csv) has one row per GitHub workflow attempt. The existing three feasibility checks are retained with inclusion set to false. Use `phase=study` and `include_in_measured_repetitions=true` for successful controlled measurements within a project. These measurements are separate from the historical study dataset. The table is selected for verified successes and cannot estimate a reliability or success rate.

## Trace a run

- `workflow_commit` identifies the validation repository revision. `source_commit` identifies the unmodified application and tests. Third-Party denotes Firebase Test Lab.
- `job_id` lists active job IDs. `artifact_id` lists the evidence artifacts. A pipe separates multiple IDs. The JSON at `telemetry_path` identifies each job and step and, for the upstream series, each API entry. Keep identifiers as text when importing the CSV.
- Schema 1 feasibility records retain their original format. Schema 2 study records include run timestamps, execution steps, evidence artifact digests and timing. The AndBible backfill includes reviewed method records. For the upstream series, `instrumentation.by_api` identifies invocation boundaries and evidence paths on the [results branch](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/upstream-measurements-v1/data/upstream).
- Raw workflow time includes waits before the first job. Use job span to separate the initial wait, counting overlapping jobs once. The API job span includes the Firebase preparation and handoff. The invocation step alone excludes those phases. Keep project, API, cache and device differences visible.

## Inclusion and audit

The [AndBible review](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/2b9a044c1b29a0b6149cfc61d4bade3d552f84dc/data/extension/andbible-v1) supports twelve within-project measurements. Its original export had the inclusion flag unset pending review. The main registry records the decision in the reviewed inclusion log.

For [the two upstream projects](../experiment/README.md), a run must be one of the [24 registered dispatches](../experiment/approved_runs.json) and match its repository, owner, first attempt, source, workflow revision, project, style and round. The full workflow, build and every required API job must succeed. The pinned workflows check source files and test identities. The recorder checks the verification step outcomes, timing and evidence artifact metadata, then appends the row and its telemetry together. It does not download APKs or run application code. Independent artifact and method review is recorded on the results branch. A passing Firebase matrix can leave individual outcomes unknown.

Failed attempts, partial results, source checks, setup failures and [shared-controller pilots](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/paired-measurements-v1/data/extension) stay outside the measured registry. Use the complete [upstream audit record](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/upstream-measurements-v1/data/upstream) for denominators, including failed attempts. The recorder never launches new tests. Duplicate run attempts and occupied study slots are rejected.
