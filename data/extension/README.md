# Shared-controller pilots only

**Excluded from the [upstream series](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/main/experiment).** The shared workflow selected only API 29 for MigrationCodelab, used a different cache policy, and included an extra job. This page retains the pilots for traceability. The [protocol](../../study/paired/README.md) identifies the pinned source, workload and execution order. See the [separate AndBible measurements](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/andbible-measurements-v1/data/extension/andbible-v1).

GitHub starts the workflow clock before admitting queued runs. **Job span** covers the first active job start to the last active job finish, including slot validation, build time and handoffs. It excludes deliberate waiting before jobs start. The **pre-job** column includes that wait and normal scheduling. **Raw** is the unadjusted workflow time. All times are seconds.

**Implementation** starts at KVM setup or Firebase APK assembly and ends at the invocation finish. It includes preparation and handoff. **Window** covers only the invocation step. Neither measure isolates time spent inside tests. Interpret results within each project and retain failed attempts.

## MigrationCodelab

4 of four pilot slots have completed records. 4 of 4 dispatches succeeded. 4 have a successful workflow and verified evidence.

[Registry](migration-v1/run_registry.csv) · [Jobs](migration-v1/jobs.csv) · [Steps](migration-v1/steps.csv) · [Cases](migration-v1/cases.csv) · [Evidence](migration-v1/evidence) · [Snapshots](migration-v1/telemetry)

| Run | Round | Style | Workflow | Test verdict | Build / test cache | Raw | Pre-job | Job span | Window | Implementation |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [53227658119](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227658119) | R1 | Third-Party | success | aggregate passed | miss / true | 432 | 3 | 428 | 79 | 141 |
| [53227780508](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227780508) | R1 | GMD | success | passed | miss / true | 747 | 369 | 377 | 133 | 134 |
| [53228502924](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53228502924) | R1 | Community | success | passed | miss / true | 683 | 351 | 331 | 105 | 105 |
| [53228536427](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53228536427) | R1 | Custom | success | passed | miss / true | 999 | 666 | 332 | 127 | 127 |


## Aegis

4 of four pilot slots have completed records. 1 of 5 dispatches succeeded. 1 have a successful workflow and verified evidence.

[Registry](aegis-v1/run_registry.csv) · [Jobs](aegis-v1/jobs.csv) · [Steps](aegis-v1/steps.csv) · [Cases](aegis-v1/cases.csv) · [Evidence](aegis-v1/evidence) · [Snapshots](aegis-v1/telemetry)

| Run | Round | Style | Workflow | Test verdict | Build / test cache | Raw | Pre-job | Job span | Window | Implementation |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [53227708101](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227708101) | R1 | GMD | failure | unverified | miss / miss | 302 | 4 | 297 | 29 | 29 |
| [53227797173](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227797173) | R1 | Community | failure | passed | miss / miss | 819 | 255 | 563 | 543 | 543 |
| [53228404177](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53228404177) | R1 | GMD | success | passed | true / miss | 1006 | 489 | 516 | 479 | 479 |
| [53228521786](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53228521786) | R1 | Custom | failure | passed | miss / miss | 1566 | 956 | 609 | 589 | 589 |
| [53228551919](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53228551919) | R1 | Third-Party | failure | failed | miss / miss | 1929 | 1550 | 378 | 207 | 358 |

- Run 53227708101 — Pre-test configuration error. Aegis GMD execution setting checked with incorrect case.
- Run 53227797173 — Parallel build got HTTP 429 downloading a Robolectric dependency. Judge instrumentation separately.
- Run 53228404177 — Fresh GMD R1 after configuration check repair. The earlier build populated a separate cache.
- Run 53228521786 — Independent build failed fetching a Robolectric dependency during the debug unit test task.
- Run 53228551919 — Test Lab reported 21 passing and 2 failing cases. The independent build also encountered HTTP 429 downloading a dependency.

## Review rules

A workflow success requires the expected jobs and one active test invocation. Verification also checks the artifact size and digest, the source and workflow revisions, and the exact method IDs. Emulator reports are cross-checked against JUnit XML. A Firebase aggregate pass leaves unknown method statuses unknown. The registry separates build, invocation and test verdicts.

The order is the observed start of the first active job. All dispatch attempts are retained. After the entry point was renamed, the remaining snapshots were collected through the same GitHub API and recorder logic offline. The recorder leaves analysis inclusion pending so the raw measurements remain independent of later inclusion decisions. The original test APKs and logs are omitted.

Rebuild these tables offline with `python3 study/paired/summary.py` from the root of this branch. To import additional snapshots, pass the parent directory of the run-ID folders containing the original build.zip, test.zip and, for Firebase, cloud.zip evidence archives.
