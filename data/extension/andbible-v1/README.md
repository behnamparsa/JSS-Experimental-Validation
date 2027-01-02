# AndBible controlled measurements

**8 of 12** planned first attempts recorded. Four configurations of one Android project, three technical repetitions each.

[AndBible source](https://github.com/AndBible/and-bible/tree/f2d85453c5801d9464fcd9bad959bd3b418a1fe0) · [Frozen workflows](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/9c293ca987cde8bb551298ac1d90ba596aa4814b/.github/workflows) · [Study protocol](https://github.com/behnamparsa/JSS-Experimental-Validation/blob/9c293ca987cde8bb551298ac1d90ba596aa4814b/study/andbible/README.md)

The four implementations target API 31 and the same 20 executed methods and one skipped class. The GitHub emulators target x86_64. Firebase uses ARM64. The upstream parallel unit-test job needs private configuration and is omitted for every style. These durations describe the instrumentation workflows in this experiment. They cannot estimate differences across repositories or between historical triggers.

## Recorded runs

All durations are seconds. The run link opens the exact GitHub Actions attempt. An exact Gradle cache hit is shown as true. A false value can indicate a partial restoration. A miss means no exact hit was reported.

| Order | Block | Style | Run | Cache | Workflow | Job interval | Pre | Window | Post | Implementation |
| ---: | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | R1 | Community | [53216050445](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53216050445/attempts/1) | miss | 602 | 598 | 38 | 535 | 29 | 535 |
| 2 | R1 | GMD | [53217327628](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53217327628/attempts/1) | miss | 690 | 686 | 44 | 612 | 34 | 612 |
| 3 | R1 | Third-Party | [53218651473](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53218651473/attempts/1) | miss | 660 | 655 | 551 | 103 | 6 | 613 |
| 4 | R1 | Custom | [53219931009](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53219931009/attempts/1) | miss | 787 | 783 | 41 | 704 | 42 | 704 |
| 5 | R2 | GMD | [53221441885](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53221441885/attempts/1) | true | 204 | 201 | 54 | 144 | 6 | 144 |
| 6 | R2 | Third-Party | [53221881902](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53221881902/attempts/1) | true | 278 | 274 | 133 | 137 | 8 | 226 |
| 7 | R2 | Custom | [53222429555](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53222429555/attempts/1) | true | 258 | 254 | 70 | 177 | 11 | 177 |
| 8 | R2 | Community | [53222973998](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53222973998/attempts/1) | true | 247 | 242 | 67 | 172 | 8 | 172 |

## How to read the timings

- **Workflow** runs from GitHub’s `run_started_at` to the completed run’s `updated_at`. The job and step decompositions each reconcile to this interval for every row.
- **Job interval** spans the earliest start and latest finish of the assigned jobs. Both Firebase jobs count, including the handoff.
- **Invocation window** is the elapsed time in `Run instrumentation tests`. For the three local emulators this includes provisioning and Gradle work. Firebase builds the APKs earlier. Its invocation includes upload, queueing, device execution and result processing.
- **Implementation** spans the first style-specific preparation step through completion of the invocation. It starts at KVM setup or APK assembly. For Firebase it includes artifact transfer, any cache save in the build job, the handoff and authentication. It overlaps the other intervals. None of these metrics isolates time spent running test methods.

## Evidence and reproduction

The [registry](run_registry.csv) links to run and job IDs. Its raw exporter flags default to false. The separate [inclusion log](inclusion.csv) identifies verified attempts used in this within-project comparison. The [timings](timing.csv) record technical validation, distinct from inclusion. See [jobs](jobs.csv), [steps](steps.csv), [case IDs](cases.csv), [GitHub snapshots](telemetry/) and [workload checks](evidence/). Firebase can report an aggregate pass while individual statuses are unknown. The case list retains those unknowns. Pilots and the Firebase connection check are excluded. The repository contains structured evidence and artifact digests. It omits APKs, credentials and raw logs.

Run from the repository root with Python 3.11 or later. The scripts work offline on these snapshots.

```bash
python3 -m unittest discover -s study/andbible
python3 study/andbible/report.py
```
