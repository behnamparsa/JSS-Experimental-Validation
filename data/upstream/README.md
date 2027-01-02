# Android instrumentation results from upstream workflows

**24 of 24 planned workflow slots** have one completed snapshot. GitHub reported 17 successful workflows. **17** also passed all evidence checks. Verified passing instrumentation outcomes cover **30 of 36** planned API entries.

**33 of 36** API entries matched the source and expected test methods. A matching test set can still produce a failure. Keep the failed and unstarted entries in the denominator for reliability analyses.

[Success-only registry on main](https://github.com/behnamparsa/JSS-Experimental-Validation/blob/main/data/run_registry.csv) · [Inclusion rules](https://github.com/behnamparsa/JSS-Experimental-Validation/blob/main/data/README.md) · [Workflow changes](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/main/experiment/upstream)

Each workflow is one dispatch. MigrationCodelab targets API 26 and 29 in parallel. Aegis targets API 31, with an independent build that can fail even when instrumentation passes. Compare MigrationCodelab on API 29. Report API 26 separately, with its GMD job treated as a compatibility probe. The [protocol](../../experiment/README.md) and [planned order](../../experiment/plan.json) describe this series. Earlier shared-controller pilots are outside these counts.

**Times are in seconds.** Raw runs from GitHub’s workflow start to its last update. Wait covers the interval before the first active job starts, including any serialization delay and runner scheduling. Job span runs from the first active job start to the last job finish. It includes handoffs and counts overlapping jobs once. API columns show the verdict, method count and API job span. The span runs from the start of the API preparation job through the invocation job finish, including any Firebase handoff. It excludes the separate project build job. The invocation windows in the CSVs are diagnostic only. Firebase assembles APKs outside its invocation window. No interval isolates time inside test methods. A failed invocation with no method records may reflect provisioning and contributes no method timing.

## MigrationCodelab

[Upstream workflow](https://github.com/android/codelab-android-compose/blob/11b4c9d97d6bb0b2676b1fed6f0a8f2653a6a18c/.github/workflows/MigrationCodelab.yaml) · [Methods and files](../../experiment/upstream/MigrationCodelab.json) · [Summary](migration-v1/summary.csv) · [Runs](migration-v1/run_registry.csv) · [API entries](migration-v1/api.csv) · [Jobs](migration-v1/jobs.csv) · [Steps](migration-v1/steps.csv) · [Methods](migration-v1/cases.csv)

| Round | Style | Run | Workflow | Build | Raw | Wait | Job span | API 26 | API 29 |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| R1 | Firebase | [53230086872](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230086872/attempts/1) | success | success | 394 | 3 | 390 | [Aggregate pass · 13/13 · 183](migration-v1/evidence/53230086872-26.json) | [Aggregate pass · 13/13 · 147](migration-v1/evidence/53230086872-29.json) |
| R1 | GMD | [53230450690](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230450690/attempts/1) | failure | success | 384 | 188 | 195 | [Failed · no method records](migration-v1/evidence/53230450690-26.json) | [Pass · 13/13 · 147](migration-v1/evidence/53230450690-29.json) |
| R1 | Community | [53230488185](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230488185/attempts/1) | success | success | 540 | 364 | 176 | [Pass · 13/13 · 113](migration-v1/evidence/53230488185-26.json) | [Pass · 13/13 · 134](migration-v1/evidence/53230488185-29.json) |
| R1 | Custom | [53230528548](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230528548/attempts/1) | success | success | 725 | 519 | 205 | [Pass · 13/13 · 154](migration-v1/evidence/53230528548-26.json) | [Pass · 13/13 · 110](migration-v1/evidence/53230528548-29.json) |
| R2 | Custom | [53230634055](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230634055/attempts/1) | success | success | 870 | 666 | 203 | [Pass · 13/13 · 151](migration-v1/evidence/53230634055-26.json) | [Pass · 13/13 · 119](migration-v1/evidence/53230634055-29.json) |
| R2 | Firebase | [53230667679](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230667679/attempts/1) | success | success | 1058 | 851 | 207 | [Aggregate pass · 13/13 · 155](migration-v1/evidence/53230667679-26.json) | [Aggregate pass · 13/13 · 150](migration-v1/evidence/53230667679-29.json) |
| R2 | Community | [53230700744](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230700744/attempts/1) | success | success | 1211 | 1042 | 168 | [Pass · 13/13 · 109](migration-v1/evidence/53230700744-26.json) | [Pass · 13/13 · 118](migration-v1/evidence/53230700744-29.json) |
| R2 | GMD | [53230736224](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230736224/attempts/1) | failure | success | 1364 | 1191 | 172 | [Failed · no method records](migration-v1/evidence/53230736224-26.json) | [Pass · 13/13 · 128](migration-v1/evidence/53230736224-29.json) |
| R3 | GMD | [53230851870](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230851870/attempts/1) | failure | success | 1478 | 1306 | 172 | [Failed · no method records](migration-v1/evidence/53230851870-26.json) | [Pass · 13/13 · 135](migration-v1/evidence/53230851870-29.json) |
| R3 | Custom | [53230890498](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230890498/attempts/1) | success | success | 1642 | 1459 | 182 | [Pass · 13/13 · 132](migration-v1/evidence/53230890498-26.json) | [Pass · 13/13 · 126](migration-v1/evidence/53230890498-29.json) |
| R3 | Firebase | [53230932351](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230932351/attempts/1) | success | success | 1819 | 1622 | 196 | [Aggregate pass · 13/13 · 145](migration-v1/evidence/53230932351-26.json) | [Aggregate pass · 13/13 · 142](migration-v1/evidence/53230932351-29.json) |
| R3 | Community | [53230971559](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230971559/attempts/1) | success | success | 1968 | 1800 | 167 | [Pass · 13/13 · 110](migration-v1/evidence/53230971559-26.json) | [Pass · 13/13 · 105](migration-v1/evidence/53230971559-29.json) |

### API 29 job spans

Includes preparation and device work. The separate build job and the initial queue wait are outside this interval. Only verified passing API entries contribute timing. A failed parallel job remains visible in the workflow table. Three repetitions provide descriptive comparisons only.

| Style | Verified / completed | Minimum (s) | Median (s) | Maximum (s) |
| --- | ---: | ---: | ---: | ---: |
| Community | 3 / 3 | 105 | 118 | 134 |
| GMD | 3 / 3 | 128 | 135 | 147 |
| Custom | 3 / 3 | 110 | 119 | 126 |
| Firebase | 3 / 3 | 142 | 147 | 150 |

## Aegis

[Upstream workflow](https://github.com/beemdevelopment/Aegis/blob/d5b5246efee1fa2c0cf2466e3df87a4f8b33a2f8/.github/workflows/build-app-workflow.yaml) · [Methods and files](../../experiment/upstream/Aegis.json) · [Summary](aegis-v1/summary.csv) · [Runs](aegis-v1/run_registry.csv) · [API entries](aegis-v1/api.csv) · [Jobs](aegis-v1/jobs.csv) · [Steps](aegis-v1/steps.csv) · [Methods](aegis-v1/cases.csv)

| Round | Style | Run | Workflow | Build | Raw | Wait | Job span | API 31 |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- |
| R1 | GMD | [53230431759](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230431759/attempts/1) | success | success | 698 | 185 | 512 | [Pass · 23/23 · 512](aegis-v1/evidence/53230431759-31.json) |
| R1 | Community | [53230467767](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230467767/attempts/1) | success | success | 1239 | 679 | 560 | [Pass · 23/23 · 559](aegis-v1/evidence/53230467767-31.json) |
| R1 | Custom | [53230508661](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230508661/attempts/1) | success | success | 1703 | 1219 | 484 | [Pass · 23/23 · 484](aegis-v1/evidence/53230508661-31.json) |
| R1 | Firebase | [53230547640](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230547640/attempts/1) | failure | failure | 2085 | 1694 | 390 | [Fail · 23/23 · 385](aegis-v1/evidence/53230547640-31.json) |
| R2 | GMD | [53230650538](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230650538/attempts/1) | success | success | 2546 | 2027 | 518 | [Pass · 23/23 · 518](aegis-v1/evidence/53230650538-31.json) |
| R2 | Custom | [53230685277](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230685277/attempts/1) | success | success | 3115 | 2527 | 587 | [Pass · 23/23 · 587](aegis-v1/evidence/53230685277-31.json) |
| R2 | Firebase | [53230719035](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230719035/attempts/1) | failure | success | 3626 | 3098 | 527 | [Fail · 23/23 · 527](aegis-v1/evidence/53230719035-31.json) |
| R2 | Community | [53230759610](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230759610/attempts/1) | success | success | 4067 | 3604 | 462 | [Pass · 23/23 · 462](aegis-v1/evidence/53230759610-31.json) |
| R3 | Custom | [53230869721](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230869721/attempts/1) | failure | failure | 4555 | 4013 | 541 | [Pass · 23/23 · 541](aegis-v1/evidence/53230869721-31.json) |
| R3 | Firebase | [53230915360](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230915360/attempts/1) | failure | success | 4986 | 4531 | 455 | [Fail · 23/23 · 454](aegis-v1/evidence/53230915360-31.json) |
| R3 | Community | [53230951424](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230951424/attempts/1) | success | success | 5429 | 4969 | 459 | [Pass · 23/23 · 459](aegis-v1/evidence/53230951424-31.json) |
| R3 | GMD | [53230989807](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230989807/attempts/1) | success | success | 5871 | 5409 | 461 | [Pass · 23/23 · 461](aegis-v1/evidence/53230989807-31.json) |

### API 31 job spans

Includes preparation and device work. The separate build job and the initial queue wait are outside this interval. Only verified passing API entries contribute timing. A failed parallel job remains visible in the workflow table. Three repetitions provide descriptive comparisons only.

| Style | Verified / completed | Minimum (s) | Median (s) | Maximum (s) |
| --- | ---: | ---: | ---: | ---: |
| Community | 3 / 3 | 459 | 462 | 559 |
| GMD | 3 / 3 | 461 | 512 | 518 |
| Custom | 3 / 3 | 484 | 541 | 587 |
| Firebase | 0 / 3 | — | — | — |

## Review queue

7 completed attempts need review. 0 planned slots have no completed snapshot. Duplicate slots after exclusions — 0. Excluded dispatches — 1.

[Gradle rejected API 26 during GMD task creation](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230450690/job/164843398321). The workflow records the supported API 29 job independently. No experimental opt-in or API substitution was used in these 24 runs.

- [53230450690](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230450690/attempts/1) · MigrationCodelab R1 GMD · API 26 unsupported by GMD
- [53230736224](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230736224/attempts/1) · MigrationCodelab R2 GMD · API 26 unsupported by GMD
- [53230851870](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230851870/attempts/1) · MigrationCodelab R3 GMD · API 26 unsupported by GMD
- [53230547640](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230547640/attempts/1) · Aegis R1 Firebase · Robolectric download failure (HTTP 429). Failed methods EmptySecretTest#testVaultEntryEmptySecret, OverallTest#testOverall
- [53230719035](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230719035/attempts/1) · Aegis R2 Firebase · Failed methods EmptySecretTest#testVaultEntryEmptySecret, OverallTest#testOverall
- [53230869721](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230869721/attempts/1) · Aegis R3 Custom · Robolectric download failure (HTTP 429)
- [53230915360](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230915360/attempts/1) · Aegis R3 Firebase · Failed methods EmptySecretTest#testVaultEntryEmptySecret, OverallTest#testOverall

### Excluded attempts

- [53230128347](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230128347/attempts/1) · Aegis R1 GMD · Pre-test setup failure. The first file verifier rejected Aegis's tracked symbolic links. No instrumentation ran. A fresh R1 was requested with the corrected verifier.

## Evidence and reproduction

Checks cover the workflow path and revision, first attempt, source receipt, Android test tree, artifact size and SHA-256, invocation and the exact method identities. Emulator checks compare the case report with the JUnit XML. An aggregate pass on Test Lab preserves unknown individual outcomes in the method table. Inspect the API tables for verification issues, matrix IDs, devices and separate timing windows. MigrationCodelab enables KVM before checkout, so its KVM-to-end interval includes toolchain setup. Upstream caches can be shared across styles. Round alone cannot identify a cache hit.

[Gradle cache observations](cache.csv) come from the build and test preparation job logs. A primary hit, a restore-key hit, a reported miss and a restoration of unknown type are distinguished. A Gradle home restoration may reuse another job’s cache. Unknown means the log supplied no recognized signal. Each row links to its job. Cloud device jobs do not use Gradle. These observations are archived separately from the ZIP-based tables.

Summary CSVs show a separate denominator for every timing measure. The workflow row uses fully verified workflows. Each API row counts verified instrumentation even if a parallel job failed. Success counts refer to the workflow or invocation step respectively. These are descriptive observations with at most three repetitions per style.

The tables follow planned order. Run timestamps give observed order. The registry retains exclusions, failures and controller revisions. Pending statuses reflect the last imported inventory. A missing record says nothing about submission. Review eligibility before statistical analysis.

Rebuild offline with Python 3.11 or later from the results branch using `python3 experiment/report.py`. Supply `--incoming DIR` to verify additional evidence. Put original evidence ZIPs in one numeric run folder per dispatch, retaining artifact names. Snapshots and reviewed case data are sufficient to rebuild the tables after ZIPs expire.
