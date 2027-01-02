# MigrationCodelab and Aegis

The [frozen plan](plan.json) records the source revision, original workflow, reference job and order for each project. The [method lists](expected.json) come from the linked upstream Android reports. Neither upstream repository is modified. The AndBible series remains frozen at [9c293ca9](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/9c293ca987cde8bb551298ac1d90ba596aa4814b) with [separate results](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/andbible-measurements-v1/data/extension/andbible-v1).

## Dispatch and evidence

Run **JSS paired study** from main as the repository owner. The workflow uses the existing trusted Firebase workflow path. Use the first selector for the complete measurement label and leave the legacy AndBible selector at check. Run the check for each new project first. It verifies Firebase device availability and access without submitting tests. Each study selection creates one fresh run. Avoid rerunning jobs. Preflight and recorder runs are excluded.

| Project | Round | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- | --- |
| MigrationCodelab | R1 | Firebase | GMD | Community | Custom |
| MigrationCodelab | R2 | Custom | Firebase | Community | GMD |
| MigrationCodelab | R3 | GMD | Custom | Firebase | Community |
| Aegis | R1 | GMD | Community | Custom | Firebase |
| Aegis | R2 | GMD | Custom | Firebase | Community |
| Aegis | R3 | Custom | Firebase | Community | GMD |

Each project has a separate serial queue. Retain actual ordering and queue delay. R2 and R3 require a successful preceding attempt of the same style at the same controller commit except for the exact unchanged predecessors documented below. If a slot fails, preserve it. Inspect the evidence before revising the protocol or assigning a new series. Firebase reserves each project and round once in private storage and submits one virtual device with no flaky retries. Device timeouts are five minutes for MigrationCodelab and ten for Aegis. No new cloud roles or credentials are needed.

The recorder writes metadata to [the measurement branch](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/paired-measurements-v1/data/extension). A successful workflow still needs evidence review. Inspect the matching run artifact for the build cache, runner image, API, actual ABI where available and case list. Preserve unknown individual outcomes even on a passing matrix. Export the evidence before 30 days. Debug APK artifacts last one day. Never commit credentials, logcat dumps or APKs to the results branch.

## Scope and interpretation

- [MigrationCodelab](https://github.com/android/codelab-android-compose/blob/11b4c9d97d6bb0b2676b1fed6f0a8f2653a6a18c/.github/workflows/MigrationCodelab.yaml) keeps the upstream assemble and lint job before the instrumentation job, CI properties and Zulu 17. Only the API 29 matrix entry is studied. The API 26 sibling is excluded. Expect 13 Sunflower methods with no skips. Community and Custom request the original x86 image. GMD uses Pixel 3 and allows the Gradle-selected ABI. Check the AVD evidence.
- [Aegis](https://github.com/beemdevelopment/Aegis/blob/d5b5246efee1fa2c0cf2466e3df87a4f8b33a2f8/.github/workflows/build-app-workflow.yaml) retains the parallel wrapper validation and build, Temurin 21, API 31, the custom runner, AndroidX Test Orchestrator and data clearing. Expect 23 methods with no skips. Community and Custom use x86_64 Pixel 3a settings. GMD requests the 64-bit Pixel 3a profile. Raw system logs and screenshots are omitted from public artifacts. The XML and HTML reports and failure status remain.
- Each project uses the same Gradle dependency cache policy across styles, with a separate key per revision and style. MigrationCodelab shares a cache between its sequential jobs. Aegis isolates its parallel jobs. Inspect actual cache hits separately for each job. No emulator cache or test filters are added.
- The Firebase job runs on an isolated runner with short-lived credentials. It checks the paired debug APKs and uses MediumPhone.arm in portrait orientation and English at the project API. The implementation interval includes assembly and handoff. Emulator invocation windows include setup. Neither interval is pure test time. Compare within project and round. Record hardware and provider differences.
- Review raw run times, wait before the first job, the job interval and implementation interval separately. Deliberate serialization can add substantial pre-job wait. Use the job interval for queue-independent comparisons when the run clock includes waiting. The slot check is common overhead. Each project contributes three technical replicates per style.

Run offline checks with `python3 -m unittest discover -s study/paired`.

## Configuration incident

[Run 53227708101](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227708101) stopped while configuring Aegis GMD. The upstream Gradle setting is declared in uppercase but returned as `androidx_test_orchestrator`. The check failed before any instrumentation method ran. [Gradle task resolution](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53227959580) confirmed the lowercase spelling, the enabled package reset and the managed task on both projects. Only case normalization changes in the Aegis device check. Keep the first failure in the operational denominator and label any subsequent GMD R1 separately. Never interpret an unexecuted slot as a passing test.

The initial configuration is [cacec16a](https://github.com/behnamparsa/JSS-Experimental-Validation/commit/cacec16a834794bfcf4d6750bbf8405cfa1e7c13). The case comparison change applies only to Aegis GMD. Aegis Community R1, MigrationCodelab Firebase and GMD R1, and both Firebase access checks use unchanged configurations. The guard recognizes only these specific first-attempt IDs across the change. Failed predecessors cannot qualify a later round. Record the controller commit per run and retain actual execution order alongside the planned sequence. Compare timing only for verified workloads.
