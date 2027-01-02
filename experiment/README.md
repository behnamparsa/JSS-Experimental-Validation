# Android instrumentation runs from upstream workflows

The [MigrationCodelab API 26 and 29 jobs](https://github.com/android/codelab-android-compose/actions/runs/47298734664) and the [Aegis API 31 job](https://github.com/beemdevelopment/Aegis/actions/runs/45998586114/job/140504146930) are the source observations. Each project has its own four files in [.github/workflows](../.github/workflows). The [original MigrationCodelab YAML](https://github.com/android/codelab-android-compose/blob/11b4c9d97d6bb0b2676b1fed6f0a8f2653a6a18c/.github/workflows/MigrationCodelab.yaml) and [original Aegis YAML](https://github.com/beemdevelopment/Aegis/blob/d5b5246efee1fa2c0cf2466e3df87a4f8b33a2f8/.github/workflows/build-app-workflow.yaml) are pinned to the exact revisions that produced those reports.

## Files and changes

| Project | Community | Custom | Gradle Managed Devices | Test Lab |
| --- | --- | --- | --- | --- |
| [MigrationCodelab](upstream/MigrationCodelab.json) | [YAML](../.github/workflows/MigrationCodelab-Community.yml) · [diff](upstream/MigrationCodelab-Community.yml.diff) | [YAML](../.github/workflows/MigrationCodelab-Custom.yml) · [diff](upstream/MigrationCodelab-Custom.yml.diff) | [YAML](../.github/workflows/MigrationCodelab-GMD.yml) · [diff](upstream/MigrationCodelab-GMD.yml.diff) | [YAML](../.github/workflows/MigrationCodelab-Firebase.yml) · [diff](upstream/MigrationCodelab-Firebase.yml.diff) |
| [Aegis](upstream/Aegis.json) | [YAML](../.github/workflows/Aegis-Community.yml) · [diff](upstream/Aegis-Community.yml.diff) | [YAML](../.github/workflows/Aegis-Custom.yml) · [diff](upstream/Aegis-Custom.yml.diff) | [YAML](../.github/workflows/Aegis-GMD.yml) · [diff](upstream/Aegis-GMD.yml.diff) | [YAML](../.github/workflows/Aegis-Firebase.yml) · [diff](upstream/Aegis-Firebase.yml.diff) |

- **Reference workload.** The two linked project manifests identify the original run and job, upstream workflow blob, test tree, every test and support file, report digest and method names. MigrationCodelab has six test classes and one helper. Both original API jobs reported the same 13 methods. Aegis has 23 methods in seven test classes, with its runner, support code and fixtures. No application or test edits, filters or automatic test retries are introduced.
- **Execution.** Each project keeps its own build, test dependencies between jobs, Java distribution and version, Gradle settings, cache mechanism, matrix and remaining preparation steps. MigrationCodelab retains its build and lint prerequisite and two parallel API entries. Aegis retains the independent build job and the test job, including its runner and data-reset policy. Preserve build failures even when instrumentation succeeds. The original caches can be shared across styles. Inspect actual cache logs and avoid assuming that R1 is always cold.
- **Necessary adaptations.** The repository owner manually dispatches on main with a repetition label. The study fetches the original revision without persisting credentials and checks the Git identities of the workflow and test files. A separate evidence upload retains case-level reports. Raw Aegis logcat and screenshots stay off the public artifact list. The dispatch trigger, additional checks and evidence steps affect total duration.
- **Style changes.** The Community emulator action and script are unchanged. Custom starts the emulator directly and invokes the upstream connected test task. GMD registers one invocation-scoped device through a Gradle initialization script, changes the task to the managed counterpart and records available image details. For MigrationCodelab, the original action leaves the hardware profile unset and GMD uses Pixel 3. For Aegis, the emulator target is Pixel 3a. Verify the resolved architecture on each runner.
- **Firebase.** The [authorized entry point](../.github/workflows/andbible-study-firebase.yml) calls each project's own Firebase YAML for its build and test APK assembly. Only isolated jobs in the entry point receive short-lived Google credentials. The existing trust configuration binds to this filename. The entry point checks device availability, APK hashes, run IDs, unique slot reservations and exact method IDs. Each API uses one English portrait MediumPhone.arm virtual device. Report ARM64 and provider differences separately. Trust settings and billing are unchanged. The two MigrationCodelab API jobs each submit one five-minute maximum test. Aegis allows ten minutes, with orchestration and package clearing.

## Compatibility and exclusions

- [Android documents API 27 and up for managed devices](https://developer.android.com/studio/test/managed-devices). We retain the original API 26 as a compatibility probe. Only MigrationCodelab GMD turns off fail-fast so an unsupported image cannot cancel API 29. A failed startup is a provisioning result and supplies no test timing. Compare all four MigrationCodelab styles on API 29 and report API 26 separately. Do not replace a device with another API level.
- [Aegis setup attempt 53230128347](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230128347) stopped at the file check before any tests ran. The initial verifier rejected upstream symbolic links. Keep this attempt in the audit trail and exclude it from measured repetitions. The corrected verifier checks the tracked links and their target contents. The app and tests are unchanged.

### Supplemental API 26 checks

[The first GMD API 26 job](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53230450690/job/164843398321) failed at task creation. The Android Gradle plugin identified an experimental opt-in for this API level. No supplemental run was submitted. The [optional supplemental workflow](../.github/workflows/MigrationCodelab-GMD-API26.yml) applies that single Gradle property on the command line and runs only the blocked API entry. Its [upstream diff](upstream/MigrationCodelab-GMD-API26.yml.diff) records the changes. These compatibility checks are outside the original 24 dispatches. Keep the original failures in the main table. Never pool timing from a single-entry workflow with the original dual-entry matrix.

## Queue and maintenance

[Run inventory and outcomes](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/upstream-measurements-v1/data/upstream) · [Live GitHub queue](https://github.com/behnamparsa/JSS-Experimental-Validation/actions)

Before further submissions, pause until the existing backlog drains. For new projects, use at most three projects at a time and at most 12 outstanding manual workflow runs in total, counting both running and waiting runs. One project round uses four slots. An API matrix counts as one workflow. Only start a full round if four slots are free.

- Release one round per project, preserving the planned order. Inspect the completed jobs, device availability, source identity and exact test names before releasing the next round. Hold the affected project on failure or missing evidence.
- Count outstanding pilot dispatches against capacity. Automatic telemetry recorders do not submit tests and are excluded from the manual count. Do not remove queued runs to hide failures.
- Use a single operator. Run the read-only preflight immediately before each batch and recheck the remaining capacity if other submissions appear. The check leaves GitHub's manual controls unchanged. It cannot suspend work already accepted or prevent independent submissions.

With the GitHub CLI signed in, run `python3 experiment/queue_check.py` for live counts. Add `--project KEY --round R1` to check admission of a planned first round. For R2 or R3 also provide `--registry PATH` pointing to the reviewed project run_registry.csv on the results branch. The check returns exit code 2 to hold a batch. A positive capacity check neither authorizes nor initiates any run.

This operating limit was introduced after both projects' R1–R3 dispatches had been submitted. It applies to future batches.

## Measurement and review

Use the order in [plan.json](plan.json), with a fresh dispatch for every style and round. The 24 planned workflows correspond to 36 device executions if all API entries run. A connection check has no device execution and contributes no measurement. Never replace a failed slot with a passing retry. Each Firebase reservation is scoped to project, series, API and round.

Keep the earlier [shared-controller pilots](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/paired-measurements-v1/data/extension) outside this series. The [new results branch](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/upstream-measurements-v1/data/upstream) stores immutable per-dispatch snapshots, with separate windows for parallel API jobs. Do not sum overlapping job durations. Record waiting before the first job separately, particularly for serialized dispatches. The job span excludes that waiting. Neither measure is pure test time.

A GitHub conclusion alone does not establish workload equivalence. Verify the evidence artifact identity and exact test IDs, retain missing and failed outcomes, and preserve unknown case statuses on Firebase aggregate passes. Debug APK pairs expire after one day. Archive the case evidence before its 30-day expiration.

To check the variants offline, download the two original YAML files at the pinned links above. Use Python 3.11 or later with PyYAML, and run from the repository root.

```bash
python3 experiment/check_workflows.py MigrationCodelab.yaml build-app-workflow.yaml
python3 -m unittest discover -s experiment
```
