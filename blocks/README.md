# Android instrumentation study

[Progress by project](../data/blocks/progress.md) · [All archived attempts](../data/blocks/run_index.csv) · [Study registry](../data/run_registry.csv) · [Live Actions queue](https://github.com/behnamparsa/JSS-Experimental-Validation/actions)

## Scope

The first three projects have an earlier record in this repository. This series covers the next 20 projects from the study list, ranks 4–23. Each eligible project and style has three independent first attempts. A planned slot counts once even when its build, tests or verification fail. The 68 configurations allow up to 204 attempts, including 33 single-device Firebase slots. No slot substitutes a rerun for a failure.

| Block | Projects | Eligible styles per project | Attempts across R1–R3 |
|---|---|---|---:|
| 1 | PersianCalendar, BlueLineConsole, PrivacyFriendlyTodoList | 4, 4, 4 | 36 |
| 2 | Catima, Diaguard, Twire | 4, 4, 4 | 36 |
| 3 | Transportr, ExifEraser, DatePickerTimeline | 4, 4, 4 | 36 |
| 4 | AndroidGifSearch, ConnectBot, AntennaPod | 2, 4, 4 | 30 |
| 5 | AmazeFileManager, JodaTimeAndroid, ShioriAndroidClient | 3, 3, 3 | 27 |
| 6 | Wire, Kfswatch, Geto | 2, 3, 3 | 24 |
| 7 | Srtdroid, ToxAndroidRefImpl | 3, 2 | 15 |

[Plan and exclusions](plan.json) records eligible styles, source links, API level, variant, module and order by repetition. [Deferred projects](deferred.json) lists ranks 24–26. Unsupported styles remain missing. Limit four-style comparisons to projects with comparable evidence. The Firebase ARM device differs from the local x86 and x86_64 emulators.

## Post-fix checks

The [R1 correction audit](../data/blocks/corrections/README.md) links the
setup failures, full follow-ups and timings for ranks 14–16. Each follow-up
used a one-time choice such as `R1-fix1-53314131973`. The last number identifies
the excluded original run. These choices were removed after verification.
The new run uses the same R1 project, source revision, workload and verification
steps. GitHub assigns a new run ID. The recorder checks the original audit and
writes a separate [correction record](../data/blocks/corrections) with the
job and step times, artifact digests, and verified telemetry when available.
Compare these runs separately. They never replace a first attempt, change
the 204-attempt denominator, or enter the primary registry. Normal admission
never proposes a correction.

## Reproduction and limitations

The unit of reproduction is the selected instrumentation job and its workload at a pinned upstream commit. [Provenance](provenance) contains the workflow blob, reference job, test source hashes, method reference and unified differences for each project. Select one upstream matrix entry and preserve the test files and filters. Project workflows keep applicable setup and build steps, isolate credentials and adapt triggering, device setup, test entry points and evidence collection. Some also retain upstream non-instrumentation work. The files do not reproduce every trigger, unrelated job or matrix entry.

The Community version retains the upstream emulator action. Custom starts the emulator directly. GMD registers managed devices and selects the corresponding Gradle test task. The owner-dispatched JSS Firebase workflow calls the project-specific build and passes the APKs to a separate Test Lab job. It reserves a single slot before submission. Tests run only in the study repository. No repository secrets or signing material are taken from upstream.

Method references have different strengths. Some come from upstream reports. Others come from source declarations cross-checked against counts. Matching those expectations cannot independently prove which methods an earlier run executed. A passing measurement requires matching source identities, case multiplicities, expected skips and verdict, including per-module or per-flavor checks where applicable. Firebase can return an aggregate pass count without individual verdicts. These statuses stay unknown. Preserve failures in the audit denominator when reporting execution reliability.

## Queue and telemetry

New Actions titles use `project / repetition / style`, for example `twire / R3 / Firebase`. The recorder and queue also recognize earlier titles with the `Blocks / ` prefix. Both forms identify the same slot. The block number remains in the plan and audit index.

Finish **one project at a time**. For each project, follow the style order for R1, then R2, then R3. Each of the four styles runs once per round where supported. A full project has 12 attempts. A project with three or two eligible styles has nine or six. The block number groups projects for reporting. The earlier runs through Diaguard R3 used the previous order, which interleaved projects within each round.

The admission check returns only unused slots for a single project. The shared GitHub concurrency group runs one measurement at a time, with at most 12 waiting or running in total. The recorder runs independently. Wait for all attempts and recorder jobs to finish, reconcile the audit index and registry, and review any failures before starting the next project. A completed project can include excluded attempts. The admission check itself cannot launch workflows. Check the live run list again before submission.

Run `python3 blocks/admission.py < snapshot.json` for read-only reconciliation. The JSON object contains `index` and `registry` as CSV strings and `runs` as the complete paginated GitHub Actions run list since 2027-01-02T03:36:45Z. Use one consistent main revision for both CSVs and the plan. A completed run awaiting its audit still blocks advancement. Every accepted run has a distinct ID. Do not resubmit an unconfirmed request without reconciling it against GitHub.

The recorder stores sanitized run, job, step and artifact metadata under [data/blocks](../data/blocks). Verified successes also receive a registry row and a linked [telemetry record](../data/telemetry). The collector relies on the workflow's verification steps and artifact metadata. It does not independently inspect the contents of the uploaded reports. Review those reports before they expire if case-level evidence is needed.

The index gives durations in seconds. Waiting before the first job includes time spent behind another style. Job span runs from the earliest active job start to the last active job finish. The invocation window covers the measured step, which can include device provisioning or remote waiting. None of these variables estimates pure test runtime. Keep the series separate from the historical observational dataset.
